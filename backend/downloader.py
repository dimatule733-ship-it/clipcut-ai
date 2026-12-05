from __future__ import annotations

import asyncio
import json
import re
import subprocess
from pathlib import Path
from typing import Any, Callable, Optional


async def probe_video(video_path: Path) -> dict[str, Any]:
    """Return duration, width, height, and has_audio for a video file via ffprobe."""
    cmd = [
        "ffprobe",
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(video_path),
    ]
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {stderr.decode(errors='ignore')}")

    data = json.loads(stdout.decode("utf-8"))
    duration = float(data.get("format", {}).get("duration", 0.0) or 0.0)
    width = 0
    height = 0
    has_audio = False

    for stream in data.get("streams", []):
        if stream.get("codec_type") == "video" and width == 0:
            width = int(stream.get("width", 0) or 0)
            height = int(stream.get("height", 0) or 0)
            if duration <= 0 and stream.get("duration"):
                duration = float(stream["duration"])
        elif stream.get("codec_type") == "audio":
            has_audio = True

    return {
        "duration": duration,
        "width": width,
        "height": height,
        "has_audio": has_audio,
    }


def _parse_vtt_subtitles(vtt_path: Path) -> list[dict[str, Any]]:
    """Parse a WebVTT subtitle file into timestamped text entries."""
    if not vtt_path.exists():
        return []
    text = vtt_path.read_text(encoding="utf-8", errors="ignore")
    entries: list[dict[str, Any]] = []
    time_re = re.compile(
        r"(?:(\d{2}):)?(\d{2}):(\d{2})\.(\d{3})\s*-->\s*(?:(\d{2}):)?(\d{2}):(\d{2})\.(\d{3})"
    )

    def to_sec(h: Optional[str], m: str, s: str, ms: str) -> float:
        return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0

    blocks = re.split(r"\n\s*\n", text)
    last_clean = ""
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        match = None
        text_start = 0
        for idx, line in enumerate(lines):
            m = time_re.search(line)
            if m:
                match = m
                text_start = idx + 1
                break
        if not match or text_start >= len(lines):
            continue
        start = to_sec(*match.groups()[:4])
        end = to_sec(*match.groups()[4:])
        raw_caption = " ".join(lines[text_start:])
        clean = re.sub(r"<[^>]+>", "", raw_caption)
        clean = re.sub(r"\s+", " ", clean).strip()
        if clean and clean != last_clean:
            entries.append({"start": round(start, 2), "end": round(end, 2), "text": clean})
            last_clean = clean
    return entries


async def download_youtube_video(
    url: str,
    job_dir: Path,
    progress_cb: Optional[Callable[[int, str], None]] = None,
    cookies_txt: Optional[str] = None,
) -> dict[str, Any]:
    """Download a YouTube video using yt-dlp and extract metadata, heatmap, and subtitles."""
    import os
    import shutil

    job_dir.mkdir(parents=True, exist_ok=True)
    output_template = str(job_dir / "source.%(ext)s")

    cookiefile_path: Optional[Path] = None
    if cookies_txt and cookies_txt.strip():
        cookiefile_path = job_dir / "cookies.txt"
        cookiefile_path.write_text(cookies_txt.strip() + "\n", encoding="utf-8")
    elif os.environ.get("YOUTUBE_COOKIES_FILE"):
        env_cookie = Path(os.environ["YOUTUBE_COOKIES_FILE"])
        if env_cookie.exists():
            cookiefile_path = env_cookie

    def _run_download() -> dict[str, Any]:
        import yt_dlp

        def hook(d: dict[str, Any]) -> None:
            if not progress_cb:
                return
            status = d.get("status")
            if status == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                downloaded = d.get("downloaded_bytes") or 0
                if total > 0:
                    pct = int(min(95, (downloaded / total) * 100))
                    progress_cb(pct, f"Загрузка видео с YouTube ({pct}%)…")
            elif status == "finished":
                progress_cb(98, "Сборка видеопотока…")

        ydl_opts: dict[str, Any] = {
            "format": "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best[ext=mp4]/best",
            "merge_output_format": "mp4",
            "outtmpl": output_template,
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "writesubtitles": False,
            "writeautomaticsub": False,
            "subtitleslangs": ["ru", "en"],
            "subtitlesformat": "vtt",
            "progress_hooks": [hook],
            "socket_timeout": 20,
        }

        node_bin = shutil.which("node")
        if node_bin:
            ydl_opts["js_runtimes"] = {"node": {"path": node_bin}}

        if cookiefile_path:
            ydl_opts["cookiefile"] = str(cookiefile_path)

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                return info
        except Exception as exc:
            msg = str(exc)
            if "403" in msg or "Sign in to confirm" in msg or "not a bot" in msg:
                raise RuntimeError(
                    "YouTube заблокировал скачивание с IP облачного сервера (HTTP 403 / проверка бота). "
                    "Чтобы обработать это видео прямо здесь, загрузи MP4-файл во вкладке «Загрузить видео с ПК», "
                    "вставь свои YouTube cookies.txt в «Настройки AI», либо запусти проект локально на своём компьютере."
                ) from exc
            raise

    info = await asyncio.to_thread(_run_download)

    video_path = job_dir / "source.mp4"
    if not video_path.exists():
        candidates = [
            p
            for p in job_dir.iterdir()
            if p.name.startswith("source.") and p.suffix.lower() in {".mp4", ".mkv", ".webm", ".mov"}
        ]
        if not candidates:
            raise RuntimeError("Не удалось найти скачанный видеофайл.")
        video_path = candidates[0]

    raw_heatmap = info.get("heatmap") or []
    heatmap: list[dict[str, float]] = []
    for item in raw_heatmap:
        if isinstance(item, dict) and "start_time" in item and "end_time" in item:
            heatmap.append(
                {
                    "start": float(item["start_time"]),
                    "end": float(item["end_time"]),
                    "value": float(item.get("value", 0.0)),
                }
            )

    subtitles: list[dict[str, Any]] = []
    for vtt in sorted(job_dir.glob("source*.vtt")):
        parsed = _parse_vtt_subtitles(vtt)
        if parsed:
            subtitles = parsed
            break

    probe = await probe_video(video_path)
    return {
        "video_path": video_path,
        "title": info.get("title") or "YouTube Видео",
        "duration": probe["duration"] or float(info.get("duration") or 0.0),
        "width": probe["width"],
        "height": probe["height"],
        "has_audio": probe["has_audio"],
        "heatmap": heatmap,
        "subtitles": subtitles,
    }


async def generate_demo_video(job_dir: Path) -> dict[str, Any]:
    """Generate a realistic 48-second multi-scene test video with distinct audio & visual peaks."""
    job_dir.mkdir(parents=True, exist_ok=True)
    video_path = job_dir / "source.mp4"

    filter_complex = (
        "color=c=#141820:s=1280x720:d=8:r=30,format=yuv420p[v0];"
        "sine=frequency=220:duration=8,volume=0.06[a0];"
        "testsrc2=s=1280x720:d=8:r=30,hue=h=t*90,format=yuv420p[v1];"
        "sine=frequency=520:duration=8,tremolo=f=6:d=0.6,volume=0.55[a1];"
        "color=c=#1b212c:s=1280x720:d=8:r=30,format=yuv420p[v2];"
        "sine=frequency=196:duration=8,volume=0.05[a2];"
        "smptebars=s=1280x720:d=8:r=30,hue=h=t*140,format=yuv420p[v3];"
        "sine=frequency=660:duration=8,tremolo=f=9:d=0.7,volume=0.75[a3];"
        "color=c=#161a22:s=1280x720:d=8:r=30,format=yuv420p[v4];"
        "sine=frequency=240:duration=8,volume=0.06[a4];"
        "testsrc=s=1280x720:d=8:r=30,hue=h=t*120,format=yuv420p[v5];"
        "sine=frequency=784:duration=8,tremolo=f=8:d=0.6,volume=0.65[a5];"
        "[v0][a0][v1][a1][v2][a2][v3][a3][v4][a4][v5][a5]concat=n=6:v=1:a=1[v][a]"
    )

    cmd = [
        "ffmpeg",
        "-y",
        "-filter_complex",
        filter_complex,
        "-map",
        "[v]",
        "-map",
        "[a]",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "24",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        str(video_path),
    ]

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"Demo video generation failed: {stderr.decode(errors='ignore')[-500:]}")

    probe = await probe_video(video_path)
    return {
        "video_path": video_path,
        "title": "Демо-видео: 6 сцен с динамичными пиками",
        "duration": probe["duration"],
        "width": probe["width"],
        "height": probe["height"],
        "has_audio": probe["has_audio"],
        "heatmap": [],
        "subtitles": [
            {"start": 0.0, "end": 7.5, "text": "Спокойное вступление и разогрев перед началом."},
            {"start": 8.0, "end": 15.8, "text": "Первый яркий момент: резкий скачок динамики и кульминация!"},
            {"start": 16.0, "end": 23.5, "text": "Пауза и спокойное объяснение деталей."},
            {"start": 24.0, "end": 31.8, "text": "Главный хайлайт видео: максимальный накал эмоций и экшн!"},
         {"start": 32.0, "end": 39.5, "text": "Переходная сцена перед финалом."},
         {"start": 40.0, "end": 47.8, "text": "Эффектная концовка с ярким финальным аккордом."},
     ],
 }