"""Anonimizacao: borrar rostos em frames e redacao de PII em texto."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from threading import Lock

import cv2
import numpy as np

logger = logging.getLogger(__name__)


# --- VIDEO -----------------------------------------------------------------

_FACE_CASCADE: cv2.CascadeClassifier | None = None
_CASCADE_LOCK = Lock()


def _get_face_cascade() -> cv2.CascadeClassifier | None:
    global _FACE_CASCADE
    if _FACE_CASCADE is not None:
        return _FACE_CASCADE
    with _CASCADE_LOCK:
        if _FACE_CASCADE is not None:
            return _FACE_CASCADE
        cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
        if not cascade_path.exists():
            logger.warning("Cascade Haar nao encontrado em %s", cascade_path)
            return None
        _FACE_CASCADE = cv2.CascadeClassifier(str(cascade_path))
        return _FACE_CASCADE


def blur_faces(image_bgr: np.ndarray, *, blur_strength: int = 51) -> np.ndarray:
    """Detecta rostos e aplica blur Gaussiano em-place (retorna copia).

    Usa Haar cascade (suficiente para prototipo). Para producao, prefira
    um detector baseado em DNN (mais robusto a angulos extremos).
    """
    cascade = _get_face_cascade()
    if cascade is None:
        return image_bgr.copy()

    out = image_bgr.copy()
    gray = cv2.cvtColor(out, cv2.COLOR_BGR2GRAY)
    faces = cascade.detectMultiScale(gray, scaleFactor=1.2, minNeighbors=5, minSize=(40, 40))
    k = max(3, blur_strength | 1)  # garante impar
    for x, y, w, h in faces:
        roi = out[y : y + h, x : x + w]
        out[y : y + h, x : x + w] = cv2.GaussianBlur(roi, (k, k), 0)
    return out


# --- TEXT ------------------------------------------------------------------

# Padroes brasileiros + email. Vale lembrar: validar mod-11 do CPF/CNS exigiria
# checks adicionais; para redacao defensiva preferimos cobrir falsos positivos
# (mais texto borrado) a deixar PII passar.
_PII_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("CPF", re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")),
    ("RG", re.compile(r"\b\d{1,2}\.?\d{3}\.?\d{3}-?[\dXx]\b")),
    ("CNS", re.compile(r"\b\d{3}\s?\d{4}\s?\d{4}\s?\d{4}\b")),
    ("TELEFONE", re.compile(r"\b(?:\+?55\s?)?(?:\(?\d{2}\)?\s?)?9?\d{4}[-\s]?\d{4}\b")),
    ("EMAIL", re.compile(r"\b[\w._%+-]+@[\w.-]+\.[A-Za-z]{2,}\b")),
    (
        "DATA_NASCIMENTO",
        re.compile(r"\b\d{2}/\d{2}/(?:19|20)\d{2}\b"),
    ),
)


def redact_pii(text: str) -> str:
    """Substitui PII identificavel por placeholders `[REDACTED:TIPO]`."""
    if not text:
        return text
    redacted = text
    for label, pattern in _PII_PATTERNS:
        redacted = pattern.sub(f"[REDACTED:{label}]", redacted)
    return redacted
