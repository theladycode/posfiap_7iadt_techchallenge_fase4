"""Endpoint de analise de video."""

from __future__ import annotations

import asyncio
import logging
import tempfile
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status

from eva.alerts.manager import get_alert_manager
from eva.config import get_settings
from eva.schemas.video import VideoAnalyzeResponse
from eva.security.audit import audit_log
from eva.storage.reports import save_report
from eva.video.pipeline import analyze_video_file

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/video", tags=["video"])


_ALLOWED_CONTENT_TYPES = {"video/mp4", "video/mpeg", "video/quicktime", "video/x-msvideo"}
_ALLOWED_SUFFIXES = {".mp4", ".mpeg", ".mpg", ".mov", ".avi"}


@router.post("/analyze", response_model=VideoAnalyzeResponse)
async def analyze_video(
    file: UploadFile = File(..., description="Arquivo de video (.mp4, .mov, .avi)"),
    context: str = Form("generico"),
    patient_pseudonym: str | None = Form(None),
    sample_fps: float = Form(2.0, ge=0.1, le=10.0),
    anonymize_faces: bool = Form(True),
) -> VideoAnalyzeResponse:
    settings = get_settings()
    if file.content_type and file.content_type not in _ALLOWED_CONTENT_TYPES:
        suffix = Path(file.filename or "").suffix.lower()
        if suffix not in _ALLOWED_SUFFIXES:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"Tipo de arquivo nao suportado: {file.content_type}",
            )

    max_bytes = settings.max_video_mb * 1024 * 1024
    raw = await file.read()
    if len(raw) == 0:
        raise HTTPException(status_code=400, detail="Arquivo vazio.")
    if len(raw) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Arquivo excede limite de {settings.max_video_mb} MB.",
        )

    suffix = Path(file.filename or "input.mp4").suffix or ".mp4"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(raw)
        tmp_path = Path(tmp.name)

    audit_log(
        "video.received",
        patient_pseudonym=patient_pseudonym,
        raw_bytes=raw,
        extra={"context": context, "size_bytes": len(raw)},
    )

    try:
        # Pipeline CPU-bound -> roda em threadpool para nao bloquear o event loop.
        report, alerts = await asyncio.to_thread(
            analyze_video_file,
            tmp_path,
            context=context,
            patient_pseudonym=patient_pseudonym,
            sample_fps=sample_fps,
            anonymize_faces=anonymize_faces,
        )
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            logger.warning("Nao foi possivel remover temporario: %s", tmp_path)

    save_report(report, kind="video")
    if alerts:
        await get_alert_manager().publish_many(alerts)
    return report
