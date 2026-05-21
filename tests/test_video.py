"""Testes leves do pipeline de video.

Nao baixamos o modelo YOLO em CI: usamos um stub que devolve deteccoes
arbitrarias. Os testes pesados (com ultralytics real) ficam para integracao.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from eva.schemas.video import VideoDetection
from eva.video import pipeline as video_pipeline
from eva.video.detector import MEDICAL_CLASS_HEURISTIC_MAP


class _FakeDetector:
    def __init__(self) -> None:
        self.calls = 0

    def detect_frame(self, image_bgr: np.ndarray):
        self.calls += 1
        from eva.video.detector import FrameAnalysis

        if self.calls % 3 == 0:
            return FrameAnalysis(
                detections=[
                    VideoDetection(
                        class_id=1,
                        class_name="bleeding_indicator",
                        confidence=0.9,
                        bbox=(0.1, 0.1, 0.4, 0.4),
                    )
                ],
                anomaly_score=0.85,
            )
        return FrameAnalysis(detections=[], anomaly_score=0.05)


@pytest.fixture
def fake_video(tmp_path: Path) -> Path:
    """Gera um pequeno mp4 sintetico para usar com opencv."""
    import cv2

    path = tmp_path / "tiny.mp4"
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, 5, (64, 64))
    for i in range(10):
        frame = np.full((64, 64, 3), i * 25, dtype=np.uint8)
        writer.write(frame)
    writer.release()
    return path


def test_pipeline_dispara_alertas_em_score_alto(fake_video, monkeypatch):
    monkeypatch.setattr(video_pipeline, "blur_faces", lambda x: x)
    report, alerts = video_pipeline.analyze_video_file(
        fake_video,
        context="cirurgia_ginecologica",
        patient_pseudonym="P-TEST",
        sample_fps=5.0,
        detector=_FakeDetector(),
        anonymize_faces=False,
    )
    assert report.frames_analyzed > 0
    assert report.alerts_emitted == len(alerts)
    assert any(a.severity.value in ("high", "critical") for a in alerts)
    assert report.classes_detected.get("bleeding_indicator", 0) >= 1


def test_mapeamento_heuristico_tem_classes_medicas():
    keys = set(MEDICAL_CLASS_HEURISTIC_MAP.keys())
    assert {"bleeding_indicator", "surgical_instrument", "anatomical_region"} <= keys
