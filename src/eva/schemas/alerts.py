"""Schemas de alertas."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


class AlertSeverity(str, Enum):
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AlertSource(str, Enum):
    VIDEO = "video"
    TEXT = "text"
    SYSTEM = "system"


class Alert(BaseModel):
    """Evento de alerta para a equipe assistencial.

    Pseudonymized: nunca inclua nome real do paciente.
    """

    alert_id: str = Field(default_factory=lambda: str(uuid4()))
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    source: AlertSource
    severity: AlertSeverity
    title: str
    message: str
    patient_pseudonym: str | None = None
    report_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
