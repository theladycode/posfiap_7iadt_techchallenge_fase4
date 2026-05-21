"""AlertManager: pub/sub em memoria + persistencia JSONL + webhook opcional.

Singleton acessivel via `get_alert_manager()`. Para producao, troque
o backend in-memory por Redis Pub/Sub ou Azure Service Bus.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

import httpx

from eva.config import get_settings
from eva.schemas.alerts import Alert
from eva.security.audit import audit_log

logger = logging.getLogger(__name__)


class AlertManager:
    """Gerencia o ciclo de vida de alertas (in-memory para o prototipo)."""

    def __init__(self, history_size: int = 500) -> None:
        self._history: deque[Alert] = deque(maxlen=history_size)
        self._subscribers: list[asyncio.Queue[Alert]] = []
        self._lock = asyncio.Lock()
        self._settings = get_settings()
        self._persist_path: Path = self._settings.report_dir / "alerts.jsonl"

    async def publish(self, alert: Alert) -> None:
        """Publica um alerta para todos os assinantes + log + webhook."""
        async with self._lock:
            self._history.append(alert)
            subscribers = list(self._subscribers)

        self._persist(alert)
        audit_log(
            "alert.published",
            patient_pseudonym=alert.patient_pseudonym,
            extra={
                "alert_id": alert.alert_id,
                "source": alert.source.value,
                "severity": alert.severity.value,
            },
        )

        for q in subscribers:
            try:
                q.put_nowait(alert)
            except asyncio.QueueFull:
                logger.warning("Fila de alertas cheia para um assinante; descartando.")

        if self._settings.alert_webhook_url:
            asyncio.create_task(self._post_webhook(alert))

    async def publish_many(self, alerts: list[Alert]) -> None:
        for a in alerts:
            await self.publish(a)

    async def subscribe(self) -> asyncio.Queue[Alert]:
        q: asyncio.Queue[Alert] = asyncio.Queue(maxsize=100)
        async with self._lock:
            self._subscribers.append(q)
        return q

    async def unsubscribe(self, q: asyncio.Queue[Alert]) -> None:
        async with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    def history(self, limit: int = 100) -> list[Alert]:
        items = list(self._history)
        return items[-limit:]

    def _persist(self, alert: Alert) -> None:
        try:
            self._persist_path.parent.mkdir(parents=True, exist_ok=True)
            with self._persist_path.open("a", encoding="utf-8") as f:
                f.write(alert.model_dump_json() + "\n")
        except OSError as exc:  # pragma: no cover
            logger.warning("Falha ao persistir alerta: %s", exc)

    async def _post_webhook(self, alert: Alert) -> None:
        url = self._settings.alert_webhook_url
        if not url:
            return
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                await client.post(url, json=json.loads(alert.model_dump_json()))
        except httpx.HTTPError as exc:
            logger.warning("Falha ao enviar webhook (%s): %s", url, exc)


_INSTANCE: AlertManager | None = None


def get_alert_manager() -> AlertManager:
    global _INSTANCE
    if _INSTANCE is None:
        _INSTANCE = AlertManager()
    return _INSTANCE


# Auxiliar para registrar inicio/fim de sessao
def system_event_alert(message: str) -> Alert:
    from eva.schemas.alerts import AlertSeverity, AlertSource

    return Alert(
        source=AlertSource.SYSTEM,
        severity=AlertSeverity.INFO,
        title="Sistema",
        message=message,
        metadata={"ts": datetime.now(timezone.utc).isoformat()},
    )
