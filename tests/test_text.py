"""Testes do modulo de texto/NLP."""

from __future__ import annotations

from eva.schemas.text import TextAnalyzeRequest, TextContext
from eva.security.anonymization import redact_pii
from eva.text.analyzer import analyze_text
from eva.text.risk_signals import detect_risk_signals


def test_redact_pii_cobre_padroes_brasileiros():
    text = (
        "CPF 123.456.789-09, email teste@exemplo.com, "
        "telefone (11) 91234-5678, nascida em 01/01/1990."
    )
    redacted = redact_pii(text)
    assert "123.456.789-09" not in redacted
    assert "teste@exemplo.com" not in redacted
    assert "91234-5678" not in redacted
    assert "01/01/1990" not in redacted
    assert "[REDACTED:" in redacted


def test_detect_signal_ideacao_suicida_critico():
    signals = detect_risk_signals("Ontem pensei em suicidio e quero morrer.")
    cats = {s.category: s for s in signals}
    assert "ideacao_suicida" in cats
    assert cats["ideacao_suicida"].severity == "critical"


def test_pos_parto_eleva_depressao_para_critico():
    req = TextAnalyzeRequest(
        text="Estou triste todos os dias e sem vontade de nada.",
        context=TextContext.POS_PARTO,
    )
    response, alerts = analyze_text(req)
    cats = {s.category: s for s in response.signals}
    assert "depressao" in cats
    assert cats["depressao"].severity == "critical"
    assert response.overall_severity == "critical"
    assert any(a.severity.value == "critical" for a in alerts)


def test_texto_neutro_nao_gera_alerta():
    req = TextAnalyzeRequest(text="Consulta tranquila, paciente bem disposta.")
    response, alerts = analyze_text(req)
    assert response.overall_severity == "info"
    assert alerts == []
