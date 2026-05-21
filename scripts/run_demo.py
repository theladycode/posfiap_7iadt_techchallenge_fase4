"""Demo end-to-end:

1. Cria um video sintetico curto (sem precisar de mp4 real).
2. POSTa em /api/v1/video/analyze.
3. POSTa um texto com sinais de risco em /api/v1/text/analyze.
4. Abre WebSocket /ws/alerts em paralelo e imprime os alertas.

Uso (com a API rodando em localhost:8000):
    python scripts/run_demo.py
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import tempfile
from pathlib import Path

import httpx


def _make_synthetic_video(path: Path, *, seconds: int = 3, fps: int = 5, size: int = 320) -> None:
    """Gera um .mp4 sintetico curto. Requer opencv."""
    import cv2
    import numpy as np

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, fps, (size, size))
    rng = np.random.default_rng(0)
    for i in range(seconds * fps):
        frame = (rng.integers(0, 255, (size, size, 3), dtype=np.uint8))
        cv2.rectangle(frame, (40 + i, 40), (140 + i, 140), (30, 30, 200), -1)
        writer.write(frame)
    writer.release()


SAMPLE_TEXT = (
    "Estou no quarto mes do pos-parto e nao consigo levantar da cama. "
    "Triste todos os dias. Nao falo com ninguem. Ontem pensei em desistir da vida. "
    "Meu telefone e (11) 91234-5678."
)


async def consume_alerts(base_url: str, duration: float) -> list[dict]:
    import websockets  # type: ignore

    ws_url = base_url.replace("http", "ws") + "/ws/alerts"
    received: list[dict] = []
    try:
        async with websockets.connect(ws_url) as ws:
            try:
                while True:
                    msg = await asyncio.wait_for(ws.recv(), timeout=duration)
                    received.append(json.loads(msg))
                    print(f"[WS] {received[-1]['severity'].upper()} - {received[-1]['title']}")
            except asyncio.TimeoutError:
                pass
    except Exception as exc:  # pragma: no cover
        print(f"[WS] erro: {exc}", file=sys.stderr)
    return received


async def main_async(base_url: str) -> None:
    async with httpx.AsyncClient(timeout=120) as client:
        # 1. healthcheck
        h = await client.get(f"{base_url}/health")
        print("health:", h.json())

        # 2. inicia consumidor WS em paralelo
        consumer = asyncio.create_task(consume_alerts(base_url, duration=20.0))

        # 3. envia video sintetico
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
            video_path = Path(tmp.name)
        _make_synthetic_video(video_path)
        with video_path.open("rb") as f:
            files = {"file": ("demo.mp4", f, "video/mp4")}
            data = {"context": "cirurgia_ginecologica", "patient_pseudonym": "P-DEMO"}
            r = await client.post(f"{base_url}/api/v1/video/analyze", files=files, data=data)
            r.raise_for_status()
            print("video.report_id:", r.json().get("report_id"))
        video_path.unlink(missing_ok=True)

        # 4. envia texto com sinais
        r2 = await client.post(
            f"{base_url}/api/v1/text/analyze",
            json={
                "text": SAMPLE_TEXT,
                "context": "pos_parto",
                "patient_pseudonym": "P-DEMO",
            },
        )
        r2.raise_for_status()
        print("text.severity:", r2.json().get("overall_severity"))

        alerts = await consumer
        print(f"\n--- {len(alerts)} alertas recebidos ---")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    args = parser.parse_args()
    asyncio.run(main_async(args.base_url))


if __name__ == "__main__":
    main()
