from __future__ import annotations

import asyncio
import json
import math
import struct
import uuid
from pathlib import Path
from typing import Any, Callable, Optional

import httpx

from .models import AnalysisConfig, HighlightSegment


async def _extract_audio_energy(video_path: Path, duration: float, has_audio: bool) -> list[float]:
    """Extract normalized 0..1 audio RMS energy per second via raw PCM pipe from ffmpeg."""
    total_secs = max(1, int(math.ceil(duration)))
    if not has_audio:
        return [0.0] * total_secs

    sample_rate = 8000
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        str(video_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        str(sample_rate),
        "-f",
        "s16le",
        "pipe:1",
    ]
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, _ = await proc.communicate()
    if proc.returncode != 0 or not stdout:
        return [0.0] * total_secs

    bytes_per_sec = sample_rate * 2
    rms_values: list[float] = []

    for sec in range(total_secs):
        chunk = stdout[sec * bytes_per_sec : (sec + 1) * bytes_per_sec]
        if len(chunk) < 2:
            rms_values.append(0.0)
            continue
        count = len(chunk) // 2
        samples = struct.unpack(f"<{count}h", chunk[: count * 2])
        step = 4
        sq_sum = 0.0
        n = 0
        for i in range(0, count, step):
            v = samples[i] / 32768.0
            sq_sum += v * v
            n += 1
        rms_values.append(math.sqrt(sq_sum / max(1, n)))

    return _normalize(rms_values)


async def _extract_visual_motion(video_path: Path, duration: float) -> list[float]:
    """Extract normalized 0..1 visual motion/scene-change intensity per second."""
    total_secs = max(1, int(math.ceil(duration)))
    fps = 2
    w, h = 96, 54
    frame_size = w * h

    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        str(video_path),
        "-an",
        "-vf",
        f"fps={fps},scale={w}:{h},format=gray",
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, _ = await proc.communicate()
    if proc.returncode != 0 or len(stdout) < frame_size * 2:
        return [0.0] * total_secs

    num_frames = len(stdout) // frame_size
    diffs_per_sec: list[list[float]] = [[] for _ in range(total_secs)]

    prev_frame = stdout[:frame_size]
    for idx in range(1, num_frames):
        curr_frame = stdout[idx * frame_size : (idx + 1) * frame_size]
        total_diff = 0
        samples = 0
        for p in range(0, frame_size, 3):
            total_diff += abs(curr_frame[p] - prev_frame[p])
            samples += 1
        mad = total_diff / max(1, samples) / 255.0
        sec = min(total_secs - 1, idx // fps)
        diffs_per_sec[sec].append(mad)
        prev_frame = curr_frame

    motion = [
        (sum(bucket) / len(bucket)) if bucket else 0.0
        for bucket in diffs_per_sec
    ]
    return _normalize(motion)


def _extract_heatmap_curve(heatmap: list[dict[str, float]], duration: float) -> list[float]:
    """Map YouTube's Most Replayed heatmap into a 0..1 per-second curve."""
    total_secs = max(1, int(math.ceil(duration)))
    if not heatmap:
        return []
    curve = [0.0] * total_secs
    for item in heatmap:
        s = max(0, int(math.floor(item["start"])))
        e = min(total_secs, int(math.ceil(item["end"])))
        val = max(0.0, float(item.get("value", 0.0)))
        for t in range(s, max(s + 1, e)):
            if t < total_secs:
                curve[t] = max(curve[t], val)
    return _normalize(curve)


def _normalize(values: list[float]) -> list[float]:
    if not values:
        return []
    lo = min(values)
    hi = max(values)
    span = hi - lo
    if span < 1e-6:
        return [0.25 if hi > 0 else 0.0 for _ in values]
    return [(v - lo) / span for v in values]


def _smooth(values: list[float], radius: int = 1) -> list[float]:
    n = len(values)
    if n <= 2 or radius <= 0:
        return list(values)
    out = []
    for i in range(n):
        lo = max(0, i - radius)
        hi = min(n, i + radius + 1)
        out.append(sum(values[lo:hi]) / (hi - lo))
    return out


def _select_local_segments(
    combined_0_100: list[float],
    audio_curve: list[float],
    motion_curve: list[float],
    heatmap_curve: list[float],
    duration: float,
    config: AnalysisConfig,
) -> list[HighlightSegment]:
    """Greedy non-overlapping window peak selector."""
    total_secs = len(combined_0_100)
    if total_secs == 0 or duration <= 0:
        return []

    max_clips = config.max_clips
    clip_len = config.clip_duration
    if config.preset == "dynamic":
        clip_len = max(5, min(clip_len, 8))
    elif config.preset == "best3":
        max_clips = min(max_clips, 3)

    effective_len = min(float(clip_len), max(4.0, duration / max(2, min(max_clips, 4))))
    win = max(3, int(round(effective_len)))
    if win >= total_secs:
        return [
            HighlightSegment(
                id=f"seg-{uuid.uuid4().hex[:6]}",
                start=0.0,
                end=round(duration, 2),
                score=round(sum(combined_0_100) / len(combined_0_100), 1),
                title="Весь фрагмент",
                reason="Короткое видео",
                source="local",
                enabled=True,
            )
        ]

    candidates: list[tuple[float, int, int]] = []
    for start_sec in range(0, total_secs - win + 1):
        end_sec = start_sec + win
        window_slice = combined_0_100[start_sec:end_sec]
        avg_score = sum(window_slice) / len(window_slice)
        peak_score = max(window_slice)
        weighted = avg_score * 0.65 + peak_score * 0.35
        candidates.append((weighted, start_sec, end_sec))

    candidates.sort(key=lambda x: x[0], reverse=True)

    selected: list[tuple[float, int, int]] = []
    min_gap = 2

    for score, s, e in candidates:
        if len(selected) >= max_clips:
            break
        overlaps = any(not (e + min_gap <= os or s >= oe + min_gap) for _, os, oe in selected)
        if not overlaps:
            selected.append((score, s, e))

    selected.sort(key=lambda x: x[1])

    segments: list[HighlightSegment] = []
    for idx, (score, s, e) in enumerate(selected, start=1):
        end_time = min(round(duration, 2), float(e))
        avg_audio = sum(audio_curve[s:e]) / max(1, e - s) if audio_curve else 0.0
        avg_motion = sum(motion_curve[s:e]) / max(1, e - s) if motion_curve else 0.0
        avg_heat = sum(heatmap_curve[s:e]) / max(1, e - s) if heatmap_curve else 0.0

        reasons = []
        source: str = "local"
        if heatmap_curve and avg_heat >= 0.55:
            reasons.append("Пик просмотров YouTube")
            source = "heatmap"
        if avg_audio >= 0.55:
            reasons.append("Всплеск громкости и эмоций")
        if avg_motion >= 0.5:
            reasons.append("Высокая динамика кадра")
        if not reasons:
            reasons.append("Локальный пик вовлечённости")

        title = f"Хайлайт #{idx}"
        if score >= 82:
            title = f"Кульминация #{idx}"
        elif avg_heat >= 0.65:
            title = f"Топ-момент зрителей #{idx}"

        segments.append(
            HighlightSegment(
                id=f"seg-{uuid.uuid4().hex[:6]}",
                start=round(float(s), 2),
                end=round(end_time, 2),
                score=round(min(99.0, max(15.0, score)), 1),
                title=title,
                reason=" · ".join(reasons),
                source=source,  # type: ignore[arg-type]
                enabled=True,
            )
        )

    return segments


async def _run_ai_semantic_selection(
    config: AnalysisConfig,
    title: str,
    duration: float,
    subtitles: list[dict[str, Any]],
    local_segments: list[HighlightSegment],
) -> tuple[Optional[list[HighlightSegment]], Optional[str]]:
    """Optionally call OpenAI or Gemini API to pick semantic highlights from transcript + peaks."""
    api_key = (config.ai_api_key or "").strip()
    if config.ai_provider == "local" or not api_key:
        return None, None

    max_clips = 3 if config.preset == "best3" else config.max_clips
    clip_len = 8 if config.preset == "dynamic" else config.clip_duration

    if subtitles:
        transcript_lines = []
        total_chars = 0
        for sub in subtitles:
            line = f"[{sub['start']:.1f}s-{sub['end']:.1f}s] {sub['text']}"
            if total_chars + len(line) > 12000:
                break
            transcript_lines.append(line)
            total_chars += len(line) + 1
        context_block = "СУБТИТРЫ ВИДЕО:\n" + "\n".join(transcript_lines)
    else:
        peaks_desc = "\n".join(
            f"- {seg.start:.1f}s–{seg.end:.1f}s (энергия {seg.score}/100, {seg.reason})"
            for seg in local_segments
        )
        context_block = (
            "Субтитры недоступны. Вот найденные аудио/видео пики:\n" + peaks_desc
        )

    custom_instruction = (
        f"\nДополнительное пожелание пользователя: {config.ai_prompt.strip()}"
        if config.ai_prompt and config.ai_prompt.strip()
        else ""
    )

    system_prompt = (
        "Ты — профессиональный видеомонтажёр и AI-режиссёр хайлайтов. "
        "Твоя задача — выбрать самые интересные, смешные, эмоциональные или ценные моменты из видео "
        "для нарезки. Верни СТРОГО валидный JSON-объект без markdown-обёрток формата:\n"
        '{"segments": [{"start": 12.0, "end": 24.0, "score": 92, "title": "Короткое название на русском", '
        '"reason": "Почему этот момент крутой (до 60 символов)"}]}'
    )
    user_prompt = (
        f"Видео: {title}\n"
        f"Общая длительность: {duration:.1f} сек.\n"
        f"Нужно выбрать до {max_clips} непересекающихся хайлайтов, ориентировочно по {clip_len} сек каждый "
        f"(в пределах от 0 до {duration:.1f} сек).{custom_instruction}\n\n"
        f"{context_block}"
    )

    try:
        async with httpx.AsyncClient(timeout=35.0) as client:
            if config.ai_provider == "openai":
                model = config.ai_model or "gpt-4o-mini"
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": model,
                        "response_format": {"type": "json_object"},
                        "temperature": 0.4,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
                resp.raise_for_status()
                raw_text = resp.json()["choices"][0]["message"]["content"]
            elif config.ai_provider == "gemini":
                model = config.ai_model or "gemini-2.0-flash"
                resp = await client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    params={"key": api_key},
                    headers={"Content-Type": "application/json"},
                    json={
                        "contents": [
                            {"parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]}
                        ],
                        "generationConfig": {
                            "responseMimeType": "application/json",
                            "temperature": 0.4,
                        },
                    },
                )
                resp.raise_for_status()
                raw_text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            else:
                return None, None

        parsed = json.loads(raw_text)
        raw_segments = parsed.get("segments", [])
        ai_segments: list[HighlightSegment] = []
        for item in raw_segments:
            s = max(0.0, min(duration - 1.0, float(item.get("start", 0.0))))
            e = max(s + 2.0, min(duration, float(item.get("end", s + clip_len))))
            if e - s < 1.5:
                continue
            ai_segments.append(
                HighlightSegment(
                    id=f"seg-{uuid.uuid4().hex[:6]}",
                    start=round(s, 2),
                    end=round(e, 2),
                    score=round(min(99.0, max(50.0, float(item.get("score", 88)))), 1),
                    title=str(item.get("title") or "AI-хайлайт")[:60],
                    reason=str(item.get("reason") or "Выбрано нейросетью по смыслу")[:90],
                    source="ai",
                    enabled=True,
                )
            )
        ai_segments.sort(key=lambda seg: seg.start)
        if ai_segments:
            return ai_segments, f"AI-анализ ({config.ai_provider.upper()}) успешно выполнен"
        return None, "AI не вернул сегменты — использован локальный анализ"
    except Exception as exc:
        return None, f"Ошибка AI API ({exc.__class__.__name__}) — использован локальный движок"


async def analyze_video(
    video_path: Path,
    duration: float,
    has_audio: bool,
    title: str,
    heatmap: list[dict[str, float]],
    subtitles: list[dict[str, Any]],
    config: AnalysisConfig,
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> dict[str, Any]:
    """Run hybrid highlight analysis: local audio + motion + heatmap, plus optional AI LLM."""
    if progress_cb:
        progress_cb(15, "Анализирую звуковую дорожку и пики эмоций…")
    audio_curve = await _extract_audio_energy(video_path, duration, has_audio)

    if progress_cb:
        progress_cb(45, "Сканирую динамику кадров и смену сцен…")
    motion_curve = await _extract_visual_motion(video_path, duration)

    heatmap_curve = _extract_heatmap_curve(heatmap, duration)

    total_secs = max(len(audio_curve), len(motion_curve), 1)
    combined: list[float] = []
    for i in range(total_secs):
        a = audio_curve[i] if i < len(audio_curve) else 0.0
        m = motion_curve[i] if i < len(motion_curve) else 0.0
        if heatmap_curve:
            h = heatmap_curve[i] if i < len(heatmap_curve) else 0.0
            val = 0.45 * h + 0.35 * a + 0.20 * m
        elif has_audio:
            val = 0.62 * a + 0.38 * m
        else:
            val = m
        combined.append(val)

    smoothed = _smooth(combined, radius=1)
    norm_combined = _normalize(smoothed)
    timeline_scores = [round(v * 100.0, 1) for v in norm_combined]

    if progress_cb:
        progress_cb(72, "Отбираю лучшие моменты и формирую таймлайн…")

    local_segments = _select_local_segments(
        combined_0_100=timeline_scores,
        audio_curve=audio_curve,
        motion_curve=motion_curve,
        heatmap_curve=heatmap_curve,
        duration=duration,
        config=config,
    )

    mode_used = "local+heatmap" if heatmap_curve else "local"
    note: Optional[str] = (
        "Использованы аудио-пики, смена сцен и карта просмотров YouTube"
        if heatmap_curve
        else "Локальный движок: анализ пиков громкости и динамики сцен"
    )
    final_segments = local_segments

    if config.ai_provider in ("openai", "gemini") and (config.ai_api_key or "").strip():
        if progress_cb:
            progress_cb(85, f"Запускаю смысловой AI-анализ ({config.ai_provider.upper()})…")
        ai_segments, ai_note = await _run_ai_semantic_selection(
            config=config,
            title=title,
            duration=duration,
            subtitles=subtitles,
            local_segments=local_segments,
        )
        if ai_segments:
            final_segments = ai_segments
            mode_used = f"hybrid-{config.ai_provider}"
        if ai_note:
            note = ai_note

    if progress_cb:
        progress_cb(100, "Анализ завершён")

    return {
        "timeline_scores": timeline_scores,
        "segments": final_segments,
        "analysis_mode_used": mode_used,
        "analysis_note": note,
    }