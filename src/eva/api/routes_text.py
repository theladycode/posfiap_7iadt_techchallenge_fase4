"""Endpoint de analise de texto."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException

from eva.alerts.manager import get_alert_manager
from eva.config import get_settings
from eva.schemas.text import TextAnalyzeRequest, TextAnalyzeResponse
from eva.security.audit import audit_log
from eva.storage.reports import save_report
from eva.text.analyzer import analyze_text

router = APIRouter(prefix="/api/v1/text", tags=["text"])


@router.post("/analyze", response_model=TextAnalyzeResponse)
async def analyze(req: TextAnalyzeRequest) -> TextAnalyzeResponse:
    settings = get_settings()
    if not req.text.strip():
        raise HTTPException(status_code=400, detail="Texto vazio.")
    if len(req.text.encode("utf-8")) > settings.max_text_kb * 1024:
        raise HTTPException(
            status_code=413,
            detail=f"Texto excede {settings.max_text_kb} KB.",
        )

    report, alerts = await asyncio.to_thread(analyze_text, req)

    audit_log(
        "text.analyzed",
        patient_pseudonym=req.patient_pseudonym,
        raw_bytes=req.text.encode("utf-8"),
        extra={
            "context": req.context.value,
            "signals_detected": [s.category for s in report.signals],
            "overall_severity": report.overall_severity,
        },
    )

    save_report(report, kind="text")
    if alerts:
        await get_alert_manager().publish_many(alerts)
    return report
