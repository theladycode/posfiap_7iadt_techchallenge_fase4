"""Testes de integracao da API FastAPI usando TestClient."""

from __future__ import annotations

from fastapi.testclient import TestClient

from eva.main import app


def test_healthcheck_ok():
    client = TestClient(app)
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["azure_mode"] == "mock"


def test_text_endpoint_e_dispara_alerta():
    client = TestClient(app)
    payload = {
        "text": "Tenho medo do meu marido e ele me bate. Ameaca de morte ontem.",
        "context": "saude_mental",
        "patient_pseudonym": "P-API",
    }
    r = client.post("/api/v1/text/analyze", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert body["overall_severity"] == "critical"
    cats = {s["category"] for s in body["signals"]}
    assert "violencia_domestica" in cats


def test_text_vazio_retorna_400():
    client = TestClient(app)
    r = client.post("/api/v1/text/analyze", json={"text": "  ", "context": "generico"})
    assert r.status_code == 400


def test_alerts_history_endpoint():
    client = TestClient(app)
    r = client.get("/api/v1/alerts")
    assert r.status_code == 200
    assert isinstance(r.json(), list)
