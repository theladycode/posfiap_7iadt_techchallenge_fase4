"""Healthcheck e metadados do sistema."""

from __future__ import annotations

from fastapi import APIRouter

from eva import __version__
from eva.azure.client import get_azure_clients
from eva.config import get_settings

router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> dict[str, str | float | int]:
    settings = get_settings()
    azure = get_azure_clients()
    return {
        "status": "ok",
        "version": __version__,
        "azure_mode": azure.mode,
        "yolo_weights": settings.yolo_weights,
        "yolo_confidence": settings.yolo_confidence,
    }
