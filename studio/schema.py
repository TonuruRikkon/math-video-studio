"""Pydantic schemas defining the contracts between all studio pipeline stages."""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class SlideEntry(BaseModel):
    page: int
    section: str = ""
    title: str = ""
    raw_text: str = ""
    has_formula_hint: bool = False
    image_path: str | None = None


class LectureDeck(BaseModel):
    source_pdf: str
    title: str
    total_pages: int
    sections: list[str] = Field(default_factory=list)
    slides: list[SlideEntry] = Field(default_factory=list)


TemplateName = Literal[
    "title_card",
    "concept_card",
    "formula_derivation",
    "subspace_2d",
    "matrix_spaces_diagram",
    "basis_change_2d",
    "discrete_signal",
    "summary_checklist",
]


class Beat(BaseModel):
    id: str = Field(..., description="Unique beat identifier, e.g. b01_intro")
    section: str = Field("", description="Chapter/section label for header badge")
    title: str = Field(..., description="Short Vietnamese title shown on screen")
    source_pages: list[int] = Field(default_factory=list, description="Slide page numbers backing this beat")
    source_type: Literal["from_slide", "ai_analogy", "mixed"] = "from_slide"
    template: TemplateName
    narration: str = Field(..., description="Clean Vietnamese display/subtitle narration text")
    tts_text: str = Field("", description="Optional TTS-friendly spoken override (falls back to narration)")
    display_latex: list[str] = Field(default_factory=list, description="Primary LaTeX formulas used in this beat")
    params: dict[str, Any] = Field(default_factory=dict, description="Template-specific parameters")
    min_duration_sec: float = Field(4.0, ge=1.0, le=120.0)


class VideoProject(BaseModel):
    project_id: str
    title: str
    course: str
    institution: str = ""
    source_pdf: str
    voice: str | None = None
    beats: list[Beat] = Field(..., min_length=1)


class BeatArtifact(BaseModel):
    beat_id: str
    cache_hash: str
    audio_path: str | None = None
    audio_duration_sec: float = 0.0
    video_path: str | None = None
    video_duration_sec: float = 0.0
    keyframe_path: str | None = None
    cached: bool = False
