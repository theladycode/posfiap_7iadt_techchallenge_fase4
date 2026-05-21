"""Orquestrador da analise de texto.

Combina:
1. Redacao de PII (CPF, RG, CNS, telefone, email) antes de qualquer log.
2. Deteccao de sinais de risco por heuristica.
3. Sentimento via modelo HuggingFace pre-treinado (carregamento preguicoso).
4. Geracao de alertas conforme severidade.
"""

from __future__ import annotations

import logging
from threading import Lock
from typing import Any

from eva.schemas.alerts import Alert, AlertSeverity, AlertSource
from eva.schemas.text import (
    TextAnalyzeRequest,
    TextAnalyzeResponse,
    TextContext,
    TextRiskSignal,
)
from eva.security.anonymization import redact_pii
from eva.text.risk_signals import detect_risk_signals, overall_severity

logger = logging.getLogger(__name__)


_SEVERITY_TO_ALERT = {
    "critical": AlertSeverity.CRITICAL,
    "high": AlertSeverity.HIGH,
    "medium": AlertSeverity.MEDIUM,
    "low": AlertSeverity.LOW,
    "info": AlertSeverity.INFO,
}


class _SentimentModel:
    """Lazy wrapper para um modelo de sentimento HuggingFace.

    Usa modelo multilingual leve por padrao. Se transformers/torch nao
    estiverem disponiveis, devolve sentimento neutro com `available=False`.
    """

    _pipeline: Any = None
    _lock: Lock = Lock()
    _available: bool | None = None

    @classmethod
    def predict(cls, text: str) -> dict[str, float]:
        if not text.strip():
            return {"label": "neutral", "score": 0.0, "available": 0.0}
        pipe = cls._get_pipeline()
        if pipe is None:
            return {"label": "neutral", "score": 0.0, "available": 0.0}
        try:
            truncated = text[:512]
            result = pipe(truncated)[0]
            label = str(result.get("label", "")).lower()
            score = float(result.get("score", 0.0))
            return {"label_raw": label, "score": round(score, 4), "available": 1.0}
        except Exception as exc:  # pragma: no cover
            logger.warning("Falha no modelo de sentimento: %s", exc)
            return {"label": "neutral", "score": 0.0, "available": 0.0}

    @classmethod
    def _get_pipeline(cls) -> Any:
        if cls._available is False:
            return None
        if cls._pipeline is not None:
            return cls._pipeline
        with cls._lock:
            if cls._pipeline is not None:
                return cls._pipeline
            try:
                from transformers import pipeline  # type: ignore

                cls._pipeline = pipeline(
                    "sentiment-analysis",
                    model="nlptown/bert-base-multilingual-uncased-sentiment",
                    truncation=True,
                )
                cls._available = True
            except Exception as exc:  # pragma: no cover - depende de ambiente
                logger.warning("transformers indisponivel (%s); sentimento desativado.", exc)
                cls._available = False
                cls._pipeline = None
        return cls._pipeline


def analyze_text(request: TextAnalyzeRequest) -> tuple[TextAnalyzeResponse, list[Alert]]:
    """Pipeline completo de analise de texto. Retorna (relatorio, alertas)."""
    redacted = redact_pii(request.text)
    signals = detect_risk_signals(request.text)
    signals = _boost_by_context(signals, request.context)
    severity = overall_severity(signals)
    sentiment = _SentimentModel.predict(redacted)

    alerts = _build_alerts(signals, request, severity)
    response = TextAnalyzeResponse(
        context=request.context,
        patient_pseudonym=request.patient_pseudonym,
        redacted_text=redacted,
        sentiment=sentiment,
        signals=signals,
        overall_severity=severity,
        alerts_emitted=len(alerts),
    )
    if not signals:
        response.extra["note"] = (
            "Nenhum sinal heuristico detectado. Resultado nao substitui avaliacao clinica."
        )
    return response, alerts


def _boost_by_context(
    signals: list[TextRiskSignal], context: TextContext
) -> list[TextRiskSignal]:
    """Eleva severidade de certos sinais quando o contexto e obstetrico/pos-parto.

    Exemplo: 'sem vontade de nada' no contexto pos_parto e tratado como
    sinal mais grave (potencial depressao pos-parto).
    """
    boost_map = {
        TextContext.POS_PARTO: {"depressao": "critical", "isolamento_social": "high"},
        TextContext.PRE_NATAL: {"sintoma_obstetrico_alarmante": "critical"},
    }
    boosts = boost_map.get(context, {})
    if not boosts:
        return signals
    for signal in signals:
        new_sev = boosts.get(signal.category)
        if new_sev:
            signal.severity = new_sev
            signal.evidence.append(f"(severidade elevada por contexto={context.value})")
    return signals


def _build_alerts(
    signals: list[TextRiskSignal],
    request: TextAnalyzeRequest,
    severity: str,
) -> list[Alert]:
    if not signals or severity in ("info",):
        return []
    severity_threshold = {"low", "medium", "high", "critical"}
    relevant = [s for s in signals if s.severity in severity_threshold]
    if not relevant:
        return []

    return [
        Alert(
            source=AlertSource.TEXT,
            severity=_SEVERITY_TO_ALERT[s.severity],
            title=f"Sinal de risco em texto: {s.category}",
            message=f"Contexto={request.context.value} | evidencias={len(s.evidence)}",
            patient_pseudonym=request.patient_pseudonym,
            metadata={
                "category": s.category,
                "score": s.score,
                "evidence_sample": s.evidence[:2],
                "context": request.context.value,
            },
        )
        for s in relevant
    ]
