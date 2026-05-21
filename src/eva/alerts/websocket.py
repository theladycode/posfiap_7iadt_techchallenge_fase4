"""Gerenciador de conexoes WebSocket para entrega de alertas em tempo real."""

from __future__ import annotations

import asyncio
import logging

from fastapi import WebSocket, WebSocketDisconnect

from eva.alerts.manager import get_alert_manager

logger = logging.getLogger(__name__)


class ConnectionManager:
    """Coordena WebSockets ativos e bombeia alertas do AlertManager para eles."""

    def __init__(self) -> None:
        self._active: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._active.add(websocket)
        logger.info("WebSocket conectado. Total=%d", len(self._active))

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._active.discard(websocket)
        logger.info("WebSocket desconectado. Total=%d", len(self._active))

    async def handle(self, websocket: WebSocket) -> None:
        """Loop principal: assina o AlertManager e envia alertas via WS."""
        await self.connect(websocket)
        queue = await get_alert_manager().subscribe()
        try:
            while True:
                alert = await queue.get()
                await websocket.send_text(alert.model_dump_json())
        except WebSocketDisconnect:
            pass
        except Exception as exc:  # pragma: no cover
            logger.warning("Erro no WebSocket: %s", exc)
        finally:
            await get_alert_manager().unsubscribe(queue)
            await self.disconnect(websocket)


_INSTANCE: ConnectionManager | None = None


def get_connection_manager() -> ConnectionManager:
    global _INSTANCE
    if _INSTANCE is None:
        _INSTANCE = ConnectionManager()
    return _INSTANCE
