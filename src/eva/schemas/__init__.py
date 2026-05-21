"""Schemas Pydantic (DTOs) compartilhados entre API e modulos."""

from .alerts import Alert, AlertSeverity, AlertSource
from .text import TextAnalyzeRequest, TextAnalyzeResponse, TextRiskSignal
from .video import VideoAnalyzeResponse, VideoDetection, VideoFrameResult

__all__ = [
    "Alert",
    "AlertSeverity",
    "AlertSource",
    "TextAnalyzeRequest",
    "TextAnalyzeResponse",
    "TextRiskSignal",
    "VideoAnalyzeResponse",
    "VideoDetection",
    "VideoFrameResult",
]
