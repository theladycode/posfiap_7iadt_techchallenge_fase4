"""Schemas para analise de texto/NLP."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


class TextContext(str, Enum):
    PRE_NATAL = "pre_natal"
    POS_PARTO = "pos_parto"
    SAUDE_MENTAL = "saude_mental"
    GENERICO = "generico"


class TextAnalyzeRequest(BaseModel):
    text: str
    context: TextContext = TextContext.GENERICO
    patient_pseudonym: str | None = None


class TextRiskSignal(BaseModel):
    """Sinal individual detectado no texto.

    Categorias possiveis (todas exigem validacao clinica antes de uso real):
      - ansiedade, depressao, ideacao_suicida, violencia_domestica,
        sintoma_obstetrico_alarmante, dor, isolamento_social
    """

    category: str
    severity: str  # info|low|medium|high|critical
    evidence: list[str] = Field(default_factory=list)
    score: float = 0.0
    source: str = "heuristic"  # heuristic|ml|azure


class TextAnalyzeResponse(BaseModel):
    report_id: str = Field(default_factory=lambda: str(uuid4()))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    context: TextContext
    patient_pseudonym: str | None = None
    redacted_text: str
    sentiment: dict[str, Any] = Field(default_factory=dict)
    signals: list[TextRiskSignal] = Field(default_factory=list)
    overall_severity: str = "info"
    alerts_emitted: int = 0
    extra: dict[str, Any] = Field(default_factory=dict)
