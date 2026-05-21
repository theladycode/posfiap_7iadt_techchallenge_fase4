"""Schemas para analise de video."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


class VideoDetection(BaseModel):
    """Uma deteccao YOLO num unico frame."""

    class_id: int
    class_name: str
    confidence: float
    bbox: tuple[float, float, float, float]  # x1, y1, x2, y2 normalized [0,1]


class VideoFrameResult(BaseModel):
    """Resultado da analise de um frame."""

    frame_index: int
    timestamp_sec: float
    detections: list[VideoDetection] = Field(default_factory=list)
    anomaly_score: float = 0.0


class VideoAnalyzeResponse(BaseModel):
    """Relatorio agregado da analise de um video."""

    report_id: str = Field(default_factory=lambda: str(uuid4()))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    context: str = "generico"
    patient_pseudonym: str | None = None
    duration_sec: float
    frames_analyzed: int
    fps_sampled: float
    classes_detected: dict[str, int] = Field(default_factory=dict)
    frames: list[VideoFrameResult] = Field(default_factory=list)
    anomalies: list[VideoFrameResult] = Field(default_factory=list)
    anomaly_score_max: float = 0.0
    anomaly_score_mean: float = 0.0
    alerts_emitted: int = 0
    notes: list[str] = Field(default_factory=list)
    extra: dict[str, Any] = Field(default_factory=dict)
