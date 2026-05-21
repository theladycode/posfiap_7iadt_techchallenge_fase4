"""Extracao de frames a partir de arquivos de video."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass(slots=True)
class Frame:
    index: int
    timestamp_sec: float
    image: np.ndarray  # BGR


@dataclass(slots=True)
class VideoMeta:
    duration_sec: float
    fps: float
    total_frames: int
    width: int
    height: int


def probe(path: str | Path) -> VideoMeta:
    """Le metadados basicos do video."""
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise FileNotFoundError(f"Nao foi possivel abrir o video: {path}")
    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        duration = (total / fps) if fps > 0 else 0.0
        return VideoMeta(duration_sec=duration, fps=fps, total_frames=total, width=w, height=h)
    finally:
        cap.release()


def iter_sampled_frames(path: str | Path, sample_fps: float = 2.0) -> Iterator[Frame]:
    """Itera frames amostrados a `sample_fps` quadros por segundo.

    Para videos de TCC isso reduz custo: 2 fps geralmente captura
    anomalias relevantes sem rodar inferencia em cada frame.
    """
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise FileNotFoundError(f"Nao foi possivel abrir o video: {path}")
    try:
        source_fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
        if source_fps <= 0:
            source_fps = 25.0  # fallback razoavel
        step = max(1, int(round(source_fps / max(sample_fps, 0.1))))
        idx = 0
        emitted = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if idx % step == 0:
                yield Frame(
                    index=emitted,
                    timestamp_sec=idx / source_fps,
                    image=frame,
                )
                emitted += 1
            idx += 1
    finally:
        cap.release()
