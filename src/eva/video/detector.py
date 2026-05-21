"""Wrapper YOLOv8 com mapeamento heuristico para categorias clinicas.

IMPORTANTE: este wrapper carrega `yolov8n.pt` (pre-treinado em COCO) por padrao.
Para detectar instrumentos cirurgicos, regioes anatomicas ou indicadores de
sangramento, e preciso treinar um modelo dedicado (ver scripts/train_yolo.py)
em dataset rotulado por especialistas. As classes COCO sao usadas apenas para
validar o pipeline.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Any

import numpy as np

from eva.schemas.video import VideoDetection

logger = logging.getLogger(__name__)


# Mapeamento heuristico: ate termos termos rotineiramente, traduzimos
# rotulos do modelo para categorias clinicas. Para um modelo medico
# customizado, basta editar o dicionario `MEDICAL_CLASS_HEURISTIC_MAP`
# para corresponder aos rotulos do dataset de treino.
MEDICAL_CLASS_HEURISTIC_MAP: dict[str, dict[str, Any]] = {
    # Classes "medicas" esperadas em um modelo customizado:
    "surgical_instrument": {"severity": "info", "anomaly_weight": 0.0},
    "anatomical_region": {"severity": "info", "anomaly_weight": 0.0},
    "bleeding_indicator": {"severity": "high", "anomaly_weight": 0.9},
    "suture_irregularity": {"severity": "medium", "anomaly_weight": 0.6},
    "unexpected_object": {"severity": "high", "anomaly_weight": 0.8},
    # Classes COCO genericas usadas como prova de pipeline:
    "person": {"severity": "info", "anomaly_weight": 0.0},
    "scissors": {"severity": "info", "anomaly_weight": 0.1},
    "knife": {"severity": "low", "anomaly_weight": 0.2},
    "bottle": {"severity": "info", "anomaly_weight": 0.0},
}


@dataclass(slots=True)
class FrameAnalysis:
    detections: list[VideoDetection]
    anomaly_score: float


class MedicalVideoDetector:
    """Detector YOLOv8 com calculo de anomalia por frame.

    Modelo carregado de forma preguicosa (lazy) e thread-safe para que a API
    nao trave no startup se o usuario apenas chamar `/health`.
    """

    _model: Any = None
    _model_lock: Lock = Lock()

    def __init__(self, weights: str | Path = "yolov8n.pt", confidence: float = 0.35) -> None:
        self.weights = str(weights)
        self.confidence = confidence

    def _load_model(self) -> Any:
        if MedicalVideoDetector._model is not None:
            return MedicalVideoDetector._model
        with MedicalVideoDetector._model_lock:
            if MedicalVideoDetector._model is None:
                try:
                    from ultralytics import YOLO
                except ImportError as exc:  # pragma: no cover - dependencia opcional em CI
                    raise RuntimeError(
                        "ultralytics nao esta instalado; rode `pip install ultralytics`"
                    ) from exc
                logger.info("Carregando pesos YOLO: %s", self.weights)
                MedicalVideoDetector._model = YOLO(self.weights)
        return MedicalVideoDetector._model

    def detect_frame(self, image_bgr: np.ndarray) -> FrameAnalysis:
        """Roda inferencia num frame BGR e retorna deteccoes + score de anomalia."""
        model = self._load_model()
        h, w = image_bgr.shape[:2]
        results = model.predict(
            image_bgr, conf=self.confidence, verbose=False, imgsz=640
        )

        detections: list[VideoDetection] = []
        score = 0.0

        for result in results:
            names = result.names if hasattr(result, "names") else {}
            if result.boxes is None:
                continue
            for box in result.boxes:
                cls_id = int(box.cls.item())
                cls_name = str(names.get(cls_id, f"class_{cls_id}"))
                conf = float(box.conf.item())
                xyxy = box.xyxy[0].tolist()
                x1, y1, x2, y2 = xyxy
                bbox_norm = (x1 / max(w, 1), y1 / max(h, 1), x2 / max(w, 1), y2 / max(h, 1))

                detections.append(
                    VideoDetection(
                        class_id=cls_id,
                        class_name=cls_name,
                        confidence=conf,
                        bbox=bbox_norm,
                    )
                )

                weight = MEDICAL_CLASS_HEURISTIC_MAP.get(cls_name, {}).get("anomaly_weight", 0.0)
                score = max(score, weight * conf)

        return FrameAnalysis(detections=detections, anomaly_score=score)
