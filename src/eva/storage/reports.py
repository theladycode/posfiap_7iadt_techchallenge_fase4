"""Persistencia de relatorios em arquivos JSON (uma pasta por dia)."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel

from eva.config import get_settings

logger = logging.getLogger(__name__)


def save_report(report: BaseModel, *, kind: str) -> Path:
    """Salva um relatorio em data/reports/YYYY-MM-DD/<kind>_<report_id>.json.

    `kind` deve ser uma string curta tipo 'video' ou 'text'.
    """
    settings = get_settings()
    report_id = getattr(report, "report_id", None) or "report"
    today = datetime.utcnow().strftime("%Y-%m-%d")
    folder = settings.report_dir / today
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{kind}_{report_id}.json"
    path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    logger.info("Relatorio salvo: %s", path)
    return path
