"""Audit log estruturado em JSONL.

Cada linha = um evento serializavel. NUNCA grave PII aqui: a anonimizacao
e responsabilidade do chamador. Para conformidade LGPD, recomenda-se
encaminhar este log a um sink imutavel (ex: Azure Monitor com retencao).
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from eva.config import get_settings

logger = logging.getLogger(__name__)
_LOCK = threading.Lock()


def _hash(value: str | bytes) -> str:
    data = value.encode("utf-8") if isinstance(value, str) else value
    return hashlib.sha256(data).hexdigest()[:16]


def audit_log(
    event: str,
    *,
    patient_pseudonym: str | None = None,
    payload_hash: str | None = None,
    raw_bytes: bytes | None = None,
    extra: dict[str, Any] | None = None,
) -> None:
    """Persiste um evento de audit no arquivo configurado em settings."""
    settings = get_settings()
    record = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "event": event,
        "patient_pseudonym": patient_pseudonym,
        "payload_hash": payload_hash or (_hash(raw_bytes) if raw_bytes else None),
        "extra": extra or {},
    }
    log_path: Path = settings.audit_log
    line = json.dumps(record, ensure_ascii=False)
    with _LOCK:
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with log_path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError as exc:  # pragma: no cover
            logger.warning("Falha ao escrever audit log: %s", exc)
