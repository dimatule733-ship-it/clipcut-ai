from __future__ import annotations

import asyncio
import json
import shutil
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .analyzer import analyze_video
from .downloader import download_youtube_video, generate_demo_video, probe_video
from .models import AnalysisConfig, DemoRequest, JobState, StitchRequest, YouTubeRequest
from .stitcher import stitch_highlights

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
DATA_DIR = BASE_DIR / "data" / "jobs"
DATA_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="ClipCut AI", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

JOBS: dict[str, JobState] = {}
JOB_META: dict[str, dict[str, Any]] = {}

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


def _update_job(job_id: str, **kwargs: Any) -> None:
    job = JOBS.get(job_id)
    if not job:
        return
    for key, value in kwargs.items():
        setattr(job, key, value)


@app.get("/")
async def serve_index() -> FileResponse:
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend not found")
    return FileResponse(index_path)


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/jobs/youtube", response_model=JobState)
async def create_youtube_job(req: YouTubeRequest) -> JobState:
    url = req.url.strip()
    if not url or not any(host in url.lower() for host in ("youtube.com", "youtu.be")):
        raise HTTPException(status_code=400, detail="Пожалуйста, вставьте корректную ссылку на YouTube.")

    job_id = uuid.uuid4().hex[:10]
    job = JobState(
        job_id=job_id,
        status="queued",
        progress=5,
        message="Подключаюсь к YouTube…",
        title="Загрузка с YouTube…",
        source_type="youtube",
        source_url=url,
    )
    JOBS[job_id] = job
    asyncio.create_task(_process_youtube_job(job_id, url, req.config, req.youtube_cookies))
    return job


async def _process_youtube_job(
    job_id: str,
    url: str,
    config: AnalysisConfig,
    youtube_cookies: str | None = None,
) -> None:
    job_dir = DATA_DIR / job_id
    try:
        _update_job(job_id, status="downloading", progress=8, message="Получаю видео и метаданные с YouTube…")

        def dl_progress(pct: int, msg: str) -> None:
            _update_job(job_id, progress=8 + int(pct * 0.42), message=msg)

        media = await download_youtube_video(
            url, job_dir, progress_cb=dl_progress, cookies_txt=youtube_cookies
        )
        JOB_META[job_id] = media

        _update_job(
            job_id,
            status="analyzing",
            progress=52,
            title=media["title"],
            duration=round(media["duration"], 2),
            width=media["width"],
            height=media["height"],
            video_url=f"/api/jobs/{job_id}/source",
            message="Запускаю анализ интересных моментов…",
        )

        def an_progress(pct: int, msg: str) -> None:
            _update_job(job_id, progress=52 + int(pct * 0.48), message=msg)

        result = await analyze_video(
            video_path=media["video_path"],
            duration=media["duration"],
            has_audio=media["has_audio"],
            title=media["title"],
            heatmap=media["heatmap"],
            subtitles=media["subtitles"],
            config=config,
            progress_cb=an_progress,
        )

        _update_job(
            job_id,
            status="ready",
            progress=100,
            message="Хайлайты найдены! Проверьте моменты и нажмите «Склеить».",
            timeline_scores=result["timeline_scores"],
            segments=result["segments"],
            analysis_mode_used=result["analysis_mode_used"],
            analysis_note=result["analysis_note"],
        )
    except Exception as exc:
        _update_job(
            job_id,
            status="error",
            progress=0,
            message="Не удалось обработать видео с YouTube",
            error=str(exc),
        )


@app.post("/api/jobs/upload", response_model=JobState)
async def create_upload_job(
    file: UploadFile = File(...),
    config_json: str = Form(default="{}"),
) -> JobState:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Файл не выбран.")

    suffix = Path(file.filename).suffix.lower()
    if suffix not in {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v"}:
        raise HTTPException(
            status_code=400,
            detail="Поддерживаются форматы MP4, MOV, WebM, MKV, AVI.",
        )

    try:
        config = AnalysisConfig(**(json.loads(config_json) if config_json else {}))
    except Exception:
        config = AnalysisConfig()

    job_id = uuid.uuid4().hex[:10]
    job_dir = DATA_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    video_path = job_dir / f"source{suffix}"

    with video_path.open("wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    title = Path(file.filename).stem
    job = JobState(
        job_id=job_id,
        status="analyzing",
        progress=12,
        message="Файл загружен, изучаю видеопоток…",
        title=title,
        source_type="upload",
        video_url=f"/api/jobs/{job_id}/source",
    )
    JOBS[job_id] = job
    asyncio.create_task(_process_local_video_job(job_id, video_path, title, config))
    return job


async def _process_local_video_job(
    job_id: str,
    video_path: Path,
    title: str,
    config: AnalysisConfig,
) -> None:
    try:
        probe = await probe_video(video_path)
        if probe["duration"] <= 0:
            raise RuntimeError("Не удалось определить длительность видеофайла.")

        media = {
            "video_path": video_path,
            "title": title,
            "duration": probe["duration"],
            "width": probe["width"],
            "height": probe["height"],
            "has_audio": probe["has_audio"],
            "heatmap": [],
            "subtitles": [],
        }
        JOB_META[job_id] = media

        _update_job(
            job_id,
            duration=round(probe["duration"], 2),
            width=probe["width"],
            height=probe["height"],
            progress=20,
            message="Ищу самые яркие моменты…",
        )

        def an_progress(pct: int, msg: str) -> None:
            _update_job(job_id, progress=20 + int(pct * 0.8), message=msg)

        result = await analyze_video(
            video_path=video_path,
            duration=probe["duration"],
            has_audio=probe["has_audio"],
            title=title,
            heatmap=[],
            subtitles=[],
            config=config,
            progress_cb=an_progress,
        )

        _update_job(
            job_id,
            status="ready",
            progress=100,
            message="Хайлайты найдены! Проверьте моменты и нажмите «Склеить».",
            timeline_scores=result["timeline_scores"],
            segments=result["segments"],
            analysis_mode_used=result["analysis_mode_used"],
            analysis_note=result["analysis_note"],
        )
    except Exception as exc:
        _update_job(
            job_id,
            status="error",
            progress=0,
            message="Ошибка анализа видео",
            error=str(exc),
        )


@app.post("/api/jobs/demo", response_model=JobState)
async def create_demo_job(req: DemoRequest) -> JobState:
    job_id = uuid.uuid4().hex[:10]
    job = JobState(
        job_id=job_id,
        status="downloading",
        progress=10,
        message="Генерирую реальное демо-видео (48 сек, 6 сцен)…",
        title="Демо-видео: 6 сцен с динамичными пиками",
        source_type="demo",
    )
    JOBS[job_id] = job
    asyncio.create_task(_process_demo_job(job_id, req.config))
    return job


async def _process_demo_job(job_id: str, config: AnalysisConfig) -> None:
    job_dir = DATA_DIR / job_id
    try:
        media = await generate_demo_video(job_dir)
        JOB_META[job_id] = media

        _update_job(
            job_id,
            status="analyzing",
            progress=40,
            title=media["title"],
            duration=round(media["duration"], 2),
            width=media["width"],
            height=media["height"],
            video_url=f"/api/jobs/{job_id}/source",
            message="Анализирую пики громкости и смену сцен…",
        )

        def an_progress(pct: int, msg: str) -> None:
            _update_job(job_id, progress=40 + int(pct * 0.6), message=msg)

        result = await analyze_video(
            video_path=media["video_path"],
            duration=media["duration"],
            has_audio=media["has_audio"],
            title=media["title"],
            heatmap=media["heatmap"],
            subtitles=media["subtitles"],
            config=config,
            progress_cb=an_progress,
        )

        _update_job(
            job_id,
            status="ready",
            progress=100,
            message="Демо-видео проанализировано! Можно склеивать хайлайты.",
            timeline_scores=result["timeline_scores"],
            segments=result["segments"],
            analysis_mode_used=result["analysis_mode_used"],
            analysis_note=result["analysis_note"],
        )
    except Exception as exc:
        _update_job(
            job_id,
            status="error",
            progress=0,
            message="Ошибка генерации демо-видео",
            error=str(exc),
        )


@app.get("/api/jobs/{job_id}", response_model=JobState)
async def get_job(job_id: str) -> JobState:
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    return job


@app.post("/api/jobs/{job_id}/reanalyze", response_model=JobState)
async def reanalyze_job(job_id: str, config: AnalysisConfig) -> JobState:
    job = JOBS.get(job_id)
    media = JOB_META.get(job_id)
    if not job or not media:
        raise HTTPException(status_code=404, detail="Задача не найдена")

    _update_job(
        job_id,
        status="analyzing",
        progress=15,
        message="Пересчитываю хайлайты с новыми настройками…",
        output_url=None,
        error=None,
    )

    async def _rerun() -> None:
        try:
            def an_progress(pct: int, msg: str) -> None:
                _update_job(job_id, progress=15 + int(pct * 0.85), message=msg)

            result = await analyze_video(
                video_path=media["video_path"],
                duration=media["duration"],
                has_audio=media["has_audio"],
                title=media["title"],
                heatmap=media.get("heatmap", []),
                subtitles=media.get("subtitles", []),
                config=config,
                progress_cb=an_progress,
            )
            _update_job(
                job_id,
                status="ready",
                progress=100,
                message="Новые хайлайты готовы!",
                timeline_scores=result["timeline_scores"],
                segments=result["segments"],
                analysis_mode_used=result["analysis_mode_used"],
                analysis_note=result["analysis_note"],
            )
        except Exception as exc:
            _update_job(
                job_id,
                status="error",
                progress=0,
                message="Ошибка повторного анализа",
                error=str(exc),
            )

    asyncio.create_task(_rerun())
    return JOBS[job_id]


@app.post("/api/jobs/{job_id}/stitch", response_model=JobState)
async def stitch_job(job_id: str, req: StitchRequest) -> JobState:
    job = JOBS.get(job_id)
    media = JOB_META.get(job_id)
    if not job or not media:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    if not req.segments:
        raise HTTPException(status_code=400, detail="Выберите хотя бы один фрагмент для склейки.")

    _update_job(
        job_id,
        status="stitching",
        progress=10,
        message="Запускаю склейку выбранных моментов…",
        error=None,
    )

    async def _run_stitch() -> None:
        try:
            out_name = f"highlights_{uuid.uuid4().hex[:6]}.mp4"
            output_path = DATA_DIR / job_id / out_name
            JOB_META[job_id]["output_path"] = output_path

            def st_progress(pct: int, msg: str) -> None:
                _update_job(job_id, progress=pct, message=msg)

            out_dur = await stitch_highlights(
                source_path=media["video_path"],
                output_path=output_path,
                segments=req.segments,
                has_audio=media["has_audio"],
                transition=req.transition,
                aspect_ratio=req.aspect_ratio,
                progress_cb=st_progress,
            )
            _update_job(
                job_id,
                status="done",
                progress=100,
                message="Готово! Нарезка склеена и готова к просмотру и скачиванию.",
                output_url=f"/api/jobs/{job_id}/output?v={out_name}",
                output_duration=out_dur,
            )
        except Exception as exc:
            _update_job(
                job_id,
                status="error",
                progress=0,
                message="Ошибка склейки видео",
                error=str(exc),
            )

    asyncio.create_task(_run_stitch())
    return JOBS[job_id]


@app.get("/api/jobs/{job_id}/source")
async def get_source_video(job_id: str) -> FileResponse:
    media = JOB_META.get(job_id)
    if not media or not Path(media["video_path"]).exists():
        raise HTTPException(status_code=404, detail="Исходное видео не найдено")
    return FileResponse(media["video_path"], media_type="video/mp4")


@app.get("/api/jobs/{job_id}/output")
async def get_output_video(job_id: str, download: bool = False) -> FileResponse:
    media = JOB_META.get(job_id)
    out_path = media.get("output_path") if media else None
    if not out_path or not Path(out_path).exists():
        raise HTTPException(status_code=404, detail="Склеенное видео ещё не готово")

    headers = {}
    if download:
        headers["Content-Disposition"] = f'attachment; filename="clipcut_highlights_{job_id}.mp4"'
    return FileResponse(out_path, media_type="video/mp4", headers=headers)