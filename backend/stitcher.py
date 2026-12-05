from __future__ import annotations

import asyncio
import math
from pathlib import Path
from typing import Callable, Optional

from .models import StitchSegmentInput


async def _compute_smart_pan_x_expr(
    source_path: Path,
    start: float,
    end: float,
) -> str:
    """Analyze segment at 1 fps to smoothly pan 9:16 crop window toward faces and action."""
    dur = max(0.5, end - start)
    w, h = 96, 54
    frame_bytes = w * h * 3

    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-ss",
        f"{start:.3f}",
        "-t",
        f"{dur:.3f}",
        "-i",
        str(source_path),
        "-an",
        "-vf",
        f"fps=1,scale={w}:{h},format=rgb24",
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
    if proc.returncode != 0 or len(stdout) < frame_bytes:
        return "(iw-ow)/2"

    num_frames = len(stdout) // frame_bytes
    if num_frames == 0:
        return "(iw-ow)/2"

    centers: list[float] = []
    prev_frame: Optional[bytes] = None

    for f_idx in range(num_frames):
        frame = stdout[f_idx * frame_bytes : (f_idx + 1) * frame_bytes]
        weighted_x = 0.0
        total_w = 0.0

        for y in range(2, h - 2, 2):
            row_off = y * w * 3
            y_weight = 1.25 if 0.15 * h <= y <= 0.72 * h else 0.75
            for x in range(2, w - 2, 2):
                idx = row_off + x * 3
                r = frame[idx]
                g = frame[idx + 1]
                b = frame[idx + 2]

                skin_score = 0.0
                if (
                    r > 85
                    and g > 40
                    and b > 20
                    and r > g
                    and r > b
                    and (r - min(g, b)) > 15
                    and abs(r - g) > 10
                ):
                    skin_score = 2.4

                prev_x_idx = idx - 6
                contrast = (
                    abs(r - frame[prev_x_idx])
                    + abs(g - frame[prev_x_idx + 1])
                    + abs(b - frame[prev_x_idx + 2])
                ) / 765.0

                motion = 0.0
                if prev_frame is not None:
                    motion = (
                        abs(r - prev_frame[idx])
                        + abs(g - prev_frame[idx + 1])
                        + abs(b - prev_frame[idx + 2])
                    ) / 765.0

                w_px = (skin_score + contrast * 1.4 + motion * 3.2) * y_weight
                if w_px > 0.18:
                    weighted_x += (x / float(w - 1)) * w_px
                    total_w += w_px

        prev_frame = frame
        cx = (weighted_x / total_w) if total_w > 1e-3 else 0.5
        centers.append(max(0.0, min(1.0, cx)))

    smoothed: list[float] = []
    n = len(centers)
    for i in range(n):
        lo = max(0, i - 2)
        hi = min(n, i + 3)
        smoothed.append(sum(centers[lo:hi]) / (hi - lo))

    alpha = 0.35
    for i in range(1, n):
        smoothed[i] = alpha * smoothed[i] + (1.0 - alpha) * smoothed[i - 1]
    for i in range(n - 2, -1, -1):
        smoothed[i] = alpha * smoothed[i] + (1.0 - alpha) * smoothed[i + 1]

    def to_pan_frac(c: float) -> float:
        mapped = (c - 0.22) / 0.56
        return round(max(0.0, min(1.0, mapped)), 3)

    fracs = [to_pan_frac(c) for c in smoothed]

    if len(fracs) == 1:
        return f"(iw-ow)*{fracs[0]:.3f}"

    step = max(1, int(math.ceil(len(fracs) / 18)))
    keyframes: list[tuple[float, float]] = [
        (float(i), fracs[i]) for i in range(0, len(fracs), step)
    ]
    if keyframes[-1][0] != float(len(fracs) - 1):
        keyframes.append((float(len(fracs) - 1), fracs[-1]))

    expr = f"{keyframes[-1][1]:.3f}"
    for i in range(len(keyframes) - 2, -1, -1):
        t0, f0 = keyframes[i]
        t1, f1 = keyframes[i + 1]
        dt = max(0.01, t1 - t0)
        df = f1 - f0
        if abs(df) < 0.005:
            seg_expr = f"{f0:.3f}"
        else:
            seg_expr = f"({f0:.3f}+({df:.4f})*((t-{t0:.2f})/{dt:.2f}))"
        expr = f"if(lt(t,{t1:.2f}),{seg_expr},{expr})"

    return f"(iw-ow)*clip({expr},0,1)"


async def stitch_highlights(
    source_path: Path,
    output_path: Path,
    segments: list[StitchSegmentInput],
    has_audio: bool = True,
    transition: str = "crossfade",
    aspect_ratio: str = "original",
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> float:
    """Trim and concatenate selected highlight segments into a high-quality MP4 via ffmpeg."""
    if not segments:
        raise ValueError("Нужно выбрать хотя бы один момент для склейки.")

    valid_segments = [s for s in segments if s.end > s.start + 0.4]
    if not valid_segments:
        raise ValueError("Выбранные фрагменты слишком короткие.")

    if progress_cb:
        progress_cb(12, f"Подготовка {len(valid_segments)} фрагментов в высоком качестве…")

    n = len(valid_segments)
    fade_dur = 0.35 if transition == "crossfade" and n > 1 else 0.0

    for seg in valid_segments:
        if fade_dur > 0 and (seg.end - seg.start) <= fade_dur * 2.5:
            fade_dur = 0.0
            break

    pan_exprs: list[str] = []
    if aspect_ratio == "vertical":
        for idx, seg in enumerate(valid_segments):
            mode = getattr(seg, "focus_mode", "auto") or "auto"
            if mode == "left":
                pan_exprs.append("(iw-ow)*0.08")
            elif mode == "right":
                pan_exprs.append("(iw-ow)*0.92")
            elif mode == "center":
                pan_exprs.append("(iw-ow)*0.5")
            else:
                if progress_cb:
                    pct = 15 + int((idx / max(1, n)) * 28)
                    progress_cb(
                        pct,
                        f"Умное слежение за кадром (клип {idx + 1} из {n})…",
                    )
                expr = await _compute_smart_pan_x_expr(source_path, seg.start, seg.end)
                pan_exprs.append(expr)

    filters: list[str] = []
    for i, seg in enumerate(valid_segments):
        if aspect_ratio == "vertical":
            x_expr = pan_exprs[i]
            video_post = (
                f"fps=30,"
                f"scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,"
                f"crop=1080:1920:'{x_expr}':(ih-oh)/2,"
                f"setsar=1,format=yuv420p"
            )
        else:
            video_post = (
                "fps=30,scale=trunc(iw/2)*2:trunc(ih/2)*2:flags=lanczos,setsar=1,format=yuv420p"
            )

        filters.append(
            f"[0:v]trim=start={seg.start:.3f}:end={seg.end:.3f},"
            f"setpts=PTS-STARTPTS,{video_post}[v{i}]"
        )
        if has_audio:
            filters.append(
                f"[0:a]atrim=start={seg.start:.3f}:end={seg.end:.3f},"
                f"asetpts=PTS-STARTPTS,aresample=async=1[a{i}]"
            )

    if n == 1:
        v_out = "[v0]"
        a_out = "[a0]" if has_audio else None
    elif fade_dur > 0:
        durations = [seg.end - seg.start for seg in valid_segments]
        curr_v = "[v0]"
        curr_a = "[a0]"
        accum = durations[0]
        for i in range(1, n):
            offset = max(0.0, accum - fade_dur)
            next_v = f"[vx{i}]" if i < n - 1 else "[vout]"
            filters.append(
                f"{curr_v}[v{i}]xfade=transition=fade:duration={fade_dur:.2f}:offset={offset:.3f}{next_v}"
            )
            curr_v = next_v
            if has_audio:
                next_a = f"[ax{i}]" if i < n - 1 else "[aout]"
                filters.append(
                    f"{curr_a}[a{i}]acrossfade=d={fade_dur:.2f}:c1=tri:c2=tri{next_a}"
                )
                curr_a = next_a
            accum = offset + durations[i]
        v_out = "[vout]"
        a_out = "[aout]" if has_audio else None
    else:
        if has_audio:
            concat_inputs = "".join(f"[v{i}][a{i}]" for i in range(n))
            filters.append(f"{concat_inputs}concat=n={n}:v=1:a=1[vout][aout]")
            v_out = "[vout]"
            a_out = "[aout]"
        else:
            concat_inputs = "".join(f"[v{i}]" for i in range(n))
            filters.append(f"{concat_inputs}concat=n={n}:v=1:a=0[vout]")
            v_out = "[vout]"
            a_out = None

    filter_complex = ";".join(filters)

    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(source_path),
        "-filter_complex",
        filter_complex,
        "-map",
        v_out,
    ]
    if a_out:
        cmd.extend(["-map", a_out, "-c:a", "aac", "-b:a", "192k"])
    else:
        cmd.append("-an")

    cmd.extend(
        [
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "fast",
            "-crf",
            "17",
            "-profile:v",
            "high",
            "-movflags",
            "+faststart",
            str(output_path),
        ]
    )

    if progress_cb:
        progress_cb(50, "Склеиваю и кодирую видео в максимальном качестве (Full HD, CRF 17)…")

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        err_tail = stderr.decode(errors="ignore")[-600:]
        raise RuntimeError(f"Ошибка ffmpeg при склейке: {err_tail}")

    if progress_cb:
        progress_cb(95, "Финализация MP4…")

    total_duration = sum(seg.end - seg.start for seg in valid_segments) - fade_dur * max(0, n - 1)
    return round(max(0.5, total_duration), 2)