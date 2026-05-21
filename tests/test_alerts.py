"""Testes do AlertManager."""

from __future__ import annotations

import asyncio

import pytest

from eva.alerts.manager import AlertManager
from eva.schemas.alerts import Alert, AlertSeverity, AlertSource


@pytest.mark.asyncio
async def test_publish_e_historico():
    mgr = AlertManager(history_size=10)
    alert = Alert(
        source=AlertSource.SYSTEM,
        severity=AlertSeverity.INFO,
        title="t",
        message="m",
    )
    await mgr.publish(alert)
    history = mgr.history()
    assert any(a.alert_id == alert.alert_id for a in history)


@pytest.mark.asyncio
async def test_subscriber_recebe_alerta():
    mgr = AlertManager()
    q = await mgr.subscribe()
    alert = Alert(
        source=AlertSource.TEXT,
        severity=AlertSeverity.HIGH,
        title="risco",
        message="depressao",
    )
    await mgr.publish(alert)
    received = await asyncio.wait_for(q.get(), timeout=1.0)
    assert received.alert_id == alert.alert_id
    await mgr.unsubscribe(q)
