"""Modulo de analise de texto/NLP."""

from .analyzer import analyze_text
from .risk_signals import RISK_LEXICON, detect_risk_signals

__all__ = ["analyze_text", "detect_risk_signals", "RISK_LEXICON"]
