"""Lexico heuristico de sinais de risco em portugues.

NAO substitui avaliacao clinica. Construido para um prototipo academico:
captura termos *literais* que devem disparar revisao humana. Falsos
positivos sao esperados e preferidos a falsos negativos para um screening
inicial. Toda decisao terapeutica deve sempre passar pelo profissional.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from eva.schemas.text import TextRiskSignal


@dataclass(frozen=True)
class _Pattern:
    category: str
    severity: str  # info|low|medium|high|critical
    patterns: tuple[str, ...]


RISK_LEXICON: tuple[_Pattern, ...] = (
    _Pattern(
        category="ideacao_suicida",
        severity="critical",
        patterns=(
            r"\bquero\s+(?:me\s+)?(?:matar|morrer)\b",
            r"\bnao\s+(?:aguento|quero)\s+mais\s+viver\b",
            r"\bpensei\s+em\s+(?:me\s+matar|suicidio)\b",
            r"\bsuicid",
            r"\bdesistir\s+da\s+vida\b",
        ),
    ),
    _Pattern(
        category="violencia_domestica",
        severity="critical",
        patterns=(
            r"\bele\s+me\s+(?:bate|bateu|empurrou|agrediu)\b",
            r"\bapanhei\b",
            r"\bsofro\s+viol[eê]ncia\b",
            r"\btenho\s+medo\s+(?:dele|do\s+meu\s+marido|do\s+meu\s+parceiro)\b",
            r"\bameac[aá]\s+de\s+morte\b",
        ),
    ),
    _Pattern(
        category="depressao",
        severity="high",
        patterns=(
            r"\bsem\s+vontade\s+de\s+nada\b",
            r"\bnao\s+sinto\s+prazer\b",
            r"\btriste\s+(?:o\s+tempo\s+todo|todos\s+os\s+dias)\b",
            r"\bnao\s+consigo\s+(?:levantar|sair\s+da\s+cama)\b",
            r"\bvazio\s+por\s+dentro\b",
        ),
    ),
    _Pattern(
        category="ansiedade",
        severity="medium",
        patterns=(
            r"\bansied",
            r"\bcora[cç][aã]o\s+acelerado\b",
            r"\bfalta\s+de\s+ar\b",
            r"\bcrise\s+de\s+p[aâ]nico\b",
            r"\bsuor\s+frio\b",
        ),
    ),
    _Pattern(
        category="sintoma_obstetrico_alarmante",
        severity="high",
        patterns=(
            r"\bsangramento\s+(?:intenso|abundante|forte)\b",
            r"\bperdi\s+(?:o\s+)?(?:liquido|tap[aã]o)\b",
            r"\bbebe\s+(?:nao\s+mexe|parou\s+de\s+mexer)\b",
            r"\bdor\s+(?:muito\s+forte|insuport[aá]vel)\s+(?:na\s+barriga|p[eé]lvica)\b",
            r"\bcontra[cç][aã]o\s+(?:forte|frequente)\b",
            r"\bvis[aã]o\s+turva\b.*\b(?:dor\s+de\s+cabec[aá]|pressao)\b",
        ),
    ),
    _Pattern(
        category="isolamento_social",
        severity="medium",
        patterns=(
            r"\bn[aã]o\s+falo\s+com\s+ningu[eé]m\b",
            r"\bsozinha\s+(?:o\s+tempo\s+todo|sempre)\b",
            r"\bafastei\s+(?:dos|de)\s+amigos\b",
        ),
    ),
    _Pattern(
        category="dor",
        severity="low",
        patterns=(
            r"\bdor\s+(?:forte|aguda|cr[oô]nica)\b",
            r"\bdor\s+(?:na\s+pelve|p[eé]lvica|nas\s+mamas)\b",
        ),
    ),
)


_SEVERITY_RANK = {"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}


def detect_risk_signals(text: str) -> list[TextRiskSignal]:
    """Retorna lista de sinais detectados por casamento de padroes."""
    if not text:
        return []
    normalized = text.lower()
    signals: dict[str, TextRiskSignal] = {}

    for pattern in RISK_LEXICON:
        evidence: list[str] = []
        for raw in pattern.patterns:
            for m in re.finditer(raw, normalized, flags=re.IGNORECASE):
                snippet = normalized[max(0, m.start() - 20) : m.end() + 20].strip()
                evidence.append(snippet)
        if not evidence:
            continue
        existing = signals.get(pattern.category)
        score = min(1.0, 0.4 + 0.15 * len(evidence))
        if existing is None or _SEVERITY_RANK[pattern.severity] > _SEVERITY_RANK[existing.severity]:
            signals[pattern.category] = TextRiskSignal(
                category=pattern.category,
                severity=pattern.severity,
                evidence=evidence[:5],
                score=round(score, 2),
                source="heuristic",
            )
        else:
            existing.evidence.extend(evidence)
            existing.evidence = existing.evidence[:5]
            existing.score = round(min(1.0, existing.score + 0.1), 2)

    return list(signals.values())


def overall_severity(signals: list[TextRiskSignal]) -> str:
    if not signals:
        return "info"
    return max(signals, key=lambda s: _SEVERITY_RANK.get(s.severity, 0)).severity
