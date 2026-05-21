"""Entrypoint FastAPI da EVA.

Subida:
    uvicorn eva.main:app --reload --port 8000
"""

from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from eva import __version__
from eva.api.health import router as health_router
from eva.api.routes_alerts import router as alerts_router
from eva.api.routes_alerts import ws_router as alerts_ws_router
from eva.api.routes_text import router as text_router
from eva.api.routes_video import router as video_router
from eva.config import get_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

settings = get_settings()

app = FastAPI(
    title="EVA - Apoio em IA a Saude da Mulher",
    description=(
        "Prototipo academico de pipeline multimodal de IA para saude da mulher. "
        "Processa video e texto, emite alertas. **NAO use em decisoes clinicas reais.**"
    ),
    version=__version__,
)

# CORS aberto so para o demo local; restrinja em producao.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(video_router)
app.include_router(text_router)
app.include_router(alerts_router)
app.include_router(alerts_ws_router)


@app.get("/", include_in_schema=False)
def root() -> dict[str, str]:
    return {
        "name": "EVA",
        "version": __version__,
        "docs": "/docs",
        "websocket_alerts": "/ws/alerts",
    }
