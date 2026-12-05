from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field


class HighlightSegment(BaseModel):
    id: str
    start: float = Field(..., ge=0.0, description="Start time in seconds")
    end: float = Field(..., gt=0.0, description="End time in seconds")
    score: float = Field(..., ge=0.0, le=100.0, description="Interest score 0-100")
    title: str
    reason: str
    source: Literal["local", "heatmap", "ai", "hybrid"] = "local"
    enabled: bool = True


class AnalysisConfig(BaseModel):
    max_clips: int = Field(default=5, ge=1, le=20)
    clip_duration: int = Field(default=12, ge=4, le=45)
    preset: Literal["dynamic", "balanced", "best3"] = "balanced"
    ai_provider: Literal["local", "openai", "gemini"] = "local"
    ai_api_key: Optional[str] = None
    ai_model: Optional[str] = None
    ai_prompt: Optional[str] = None


class YouTubeRequest(BaseModel):
    url: str
    config: AnalysisConfig = Field(default_factory=AnalysisConfig)
    youtube_cookies: Optional[str] = None


class DemoRequest(BaseModel):
    config: AnalysisConfig = Field(default_factory=AnalysisConfig)


class StitchSegmentInput(BaseModel):
    start: float = Field(..., ge=0.0)
    end: float = Field(..., gt=0.0)
    title: Optional[str] = None
    focus_mode: Literal["auto", "left", "center", "right"] = "auto"


class StitchRequest(BaseModel):
    segments: list[StitchSegmentInput]
    transition: Literal["cut", "crossfade"] = "crossfade"
    aspect_ratio: Literal["original", "vertical"] = "original"


class JobState(BaseModel):
    job_id: str
    status: Literal[
        "queued",
        "downloading",
        "analyzing",
        "ready",
        "stitching",
        "done",
        "error",
    ]
    progress: int = Field(default=0, ge=0, le=100)
    message: str = ""
    title: str = ""
    source_type: Literal["youtube", "upload", "demo"] = "upload"
    source_url: Optional[str] = None
    duration: float = 0.0
    width: int = 0
    height: int = 0
    analysis_mode_used: str = "local"
    analysis_note: Optional[str] = None
    timeline_scores: list[float] = Field(default_factory=list)
    segments: list[HighlightSegment] = Field(default_factory=list)
    video_url: Optional[str] = None
    output_url: Optional[str] = None
    output_duration: Optional[float] = None
    error: Optional[str] = None