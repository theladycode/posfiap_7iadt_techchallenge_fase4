"""Pipeline: extrai frames -> detecta -> anonimiza -> agrega -> dispara alertas."""

from __future__ import annotations

import logging
from collections import Counter
from pathlib import Path

from eva.schemas.alerts import Alert, AlertSeverity, AlertSource
from eva.schemas.video import VideoAnalyzeResponse, VideoFrameResult
from eva.security.anonymization import blur_faces
from eva.video.detector import MEDICAL_CLASS_HEURISTIC_MAP, MedicalVideoDetector
from eva.video.frame_extractor import iter_sampled_frames, probe

logger = logging.getLogger(__name__)

# Limiares de severidade derivados do anomaly_score agregado por frame.
# Valores conservadores para um prototipo academico.
_SEVERITY_THRESHOLDS = (
    (0.85, AlertSeverity.CRITICAL),
    (0.65, AlertSeverity.HIGH),
    (0.40, AlertSeverity.MEDIUM),
    (0.20, AlertSeverity.LOW),
)


def _severity_from_score(score: float) -> AlertSeverity:
    for threshold, severity in _SEVERITY_THRESHOLDS:
        if score >= threshold:
            return severity
    return AlertSeverity.INFO


def analyze_video_file(
    path: str | Path,
    *,
    context: str = "generico",
    patient_pseudonym: str | None = None,
    sample_fps: float = 2.0,
    detector: MedicalVideoDetector | None = None,
    anonymize_faces: bool = True,
) -> tuple[VideoAnalyzeResponse, list[Alert]]:
    """Analisa um arquivo de video e retorna (relatorio, alertas).

    Quem chamar e responsavel por publicar os alertas no AlertManager.
    """
    path = Path(path)
    meta = probe(path)
    detector = detector or MedicalVideoDetector()

    frame_results: list[VideoFrameResult] = []
    anomalies: list[VideoFrameResult] = []
    class_counter: Counter[str] = Counter()
    alerts: list[Alert] = []

    response = VideoAnalyzeResponse(
        context=context,
        patient_pseudonym=patient_pseudonym,
        duration_sec=meta.duration_sec,
        frames_analyzed=0,
        fps_sampled=sample_fps,
    )

    for frame in iter_sampled_frames(path, sample_fps=sample_fps):
        image = blur_faces(frame.image) if anonymize_faces else frame.image
        analysis = detector.detect_frame(image)

        result = VideoFrameResult(
            frame_index=frame.index,
            timestamp_sec=round(frame.timestamp_sec, 3),
            detections=analysis.detections,
            anomaly_score=round(analysis.anomaly_score, 4),
        )
        frame_results.append(result)
        for det in analysis.detections:
            class_counter[det.class_name] += 1

        if analysis.anomaly_score >= 0.2:
            anomalies.append(result)
            severity = _severity_from_score(analysis.anomaly_score)
            top_detections = sorted(analysis.detections, key=lambda d: -d.confidence)[:3]
            alerts.append(
                Alert(
                    source=AlertSource.VIDEO,
                    severity=severity,
                    title=f"Anomalia detectada em video ({context})",
                    message=(
                        f"Frame {frame.index} (t={frame.timestamp_sec:.2f}s) "
                        f"score={analysis.anomaly_score:.2f}"
                    ),
                    patient_pseudonym=patient_pseudonym,
                    report_id=response.report_id,
                    metadata={
                        "frame_index": frame.index,
                        "timestamp_sec": frame.timestamp_sec,
                        "anomaly_score": analysis.anomaly_score,
                        "top_detections": [
                            {"class": d.class_name, "confidence": d.confidence}
                            for d in top_detections
                        ],
                    },
                )
            )

    scores = [f.anomaly_score for f in frame_results] or [0.0]
    response.frames = frame_results
    response.anomalies = anomalies
    response.frames_analyzed = len(frame_results)
    response.classes_detected = dict(class_counter)
    response.anomaly_score_max = round(max(scores), 4)
    response.anomaly_score_mean = round(sum(scores) / len(scores), 4)
    response.alerts_emitted = len(alerts)

    if not any(name in MEDICAL_CLASS_HEURISTIC_MAP for name in class_counter):
        response.notes.append(
            "Nenhuma classe do mapa medico foi detectada. Usando pesos COCO genericos: "
            "treine o YOLOv8 num dataset rotulado para deteccao clinica real."
        )
    if anonymize_faces:
        response.notes.append("Rostos detectados foram borrados antes da inferencia/armazenamento.")

    return response, alerts
