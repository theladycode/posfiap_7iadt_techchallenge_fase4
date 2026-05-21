"""Endpoints REST e WebSocket para alertas."""

from __future__ import annotations

from fastapi import APIRouter, Query, WebSocket

from eva.alerts.manager import get_alert_manager
from eva.alerts.websocket import get_connection_manager
from eva.schemas.alerts import Alert

router = APIRouter(prefix="/api/v1/alerts", tags=["alerts"])
ws_router = APIRouter(tags=["alerts"])


@router.get("", response_model=list[Alert])
def list_alerts(limit: int = Query(50, ge=1, le=500)) -> list[Alert]:
    return get_alert_manager().history(limit=limit)


@ws_router.websocket("/ws/alerts")
async def alerts_websocket(websocket: WebSocket) -> None:
    """Stream de alertas em tempo real.

    Cada mensagem e o JSON serializado do schema `Alert`.
    """
    await get_connection_manager().handle(websocket)
