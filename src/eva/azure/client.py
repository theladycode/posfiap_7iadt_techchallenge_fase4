"""Interface unica para Azure Cognitive Services.

Mantemos a *mesma* superficie publica para implementacoes mock e real.
A escolha e feita por `EVA_AZURE_MODE` em settings:
  - `mock`  -> usa `stubs.py` (default)
  - `real`  -> instancia clientes Azure SDK reais

Para passar de mock para real:
1. `pip install azure-cognitiveservices-vision-computervision azure-ai-textanalytics`
2. Preencher credenciais em `.env`
3. Setar `EVA_AZURE_MODE=real`
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Protocol

from eva.azure.stubs import (
    MockTextAnalyticsClient,
    MockVisionClient,
)
from eva.config import get_settings

logger = logging.getLogger(__name__)


class VisionClient(Protocol):
    def describe_image(self, image_bytes: bytes) -> dict[str, Any]: ...
    def analyze_tags(self, image_bytes: bytes) -> dict[str, Any]: ...


class TextAnalyticsClient(Protocol):
    def detect_language(self, text: str) -> dict[str, Any]: ...
    def analyze_sentiment(self, text: str) -> dict[str, Any]: ...
    def extract_key_phrases(self, text: str) -> list[str]: ...


@dataclass(slots=True)
class AzureClients:
    vision: VisionClient
    text: TextAnalyticsClient
    mode: str


def _build_real_clients() -> AzureClients:  # pragma: no cover - exige creds reais
    """Constroi clientes Azure reais quando EVA_AZURE_MODE=real.

    Mantemos isto dentro de uma funcao para que os imports do SDK Azure
    sejam preguicosos: se o usuario rodar em modo mock, nao paga o custo
    de importar pacotes opcionais.
    """
    settings = get_settings()
    try:
        from azure.ai.textanalytics import TextAnalyticsClient as RealText
        from azure.cognitiveservices.vision.computervision import (
            ComputerVisionClient as RealVision,
        )
        from azure.core.credentials import AzureKeyCredential
        from msrest.authentication import CognitiveServicesCredentials
    except ImportError as exc:
        raise RuntimeError(
            "Azure SDKs nao instalados. Veja requirements.txt (secao opcional)."
        ) from exc

    if not (settings.azure_vision_endpoint and settings.azure_vision_key):
        raise RuntimeError("Credenciais Azure Vision ausentes.")
    if not (settings.azure_text_endpoint and settings.azure_text_key):
        raise RuntimeError("Credenciais Azure Text Analytics ausentes.")

    vision_real = RealVision(
        settings.azure_vision_endpoint,
        CognitiveServicesCredentials(settings.azure_vision_key),
    )
    text_real = RealText(
        endpoint=settings.azure_text_endpoint,
        credential=AzureKeyCredential(settings.azure_text_key),
    )

    # Adaptamos os SDK reais a nossa Protocol-interface via thin wrappers.
    class _VisionAdapter:
        def describe_image(self, image_bytes: bytes) -> dict[str, Any]:
            from io import BytesIO

            desc = vision_real.describe_image_in_stream(BytesIO(image_bytes))
            return {
                "captions": [
                    {"text": c.text, "confidence": c.confidence} for c in desc.captions
                ],
                "tags": list(desc.tags),
            }

        def analyze_tags(self, image_bytes: bytes) -> dict[str, Any]:
            from io import BytesIO

            tags = vision_real.tag_image_in_stream(BytesIO(image_bytes))
            return {"tags": [{"name": t.name, "confidence": t.confidence} for t in tags.tags]}

    class _TextAdapter:
        def detect_language(self, text: str) -> dict[str, Any]:
            res = text_real.detect_language([text])[0]
            return {"language": res.primary_language.iso6391_name, "confidence": res.primary_language.confidence_score}

        def analyze_sentiment(self, text: str) -> dict[str, Any]:
            res = text_real.analyze_sentiment([text])[0]
            return {
                "sentiment": res.sentiment,
                "scores": {
                    "positive": res.confidence_scores.positive,
                    "neutral": res.confidence_scores.neutral,
                    "negative": res.confidence_scores.negative,
                },
            }

        def extract_key_phrases(self, text: str) -> list[str]:
            res = text_real.extract_key_phrases([text])[0]
            return list(res.key_phrases)

    return AzureClients(vision=_VisionAdapter(), text=_TextAdapter(), mode="real")


_INSTANCE: AzureClients | None = None


def get_azure_clients() -> AzureClients:
    global _INSTANCE
    if _INSTANCE is not None:
        return _INSTANCE
    settings = get_settings()
    if settings.azure_mode == "real":
        logger.info("Inicializando clientes Azure reais.")
        _INSTANCE = _build_real_clients()
    else:
        logger.info("Inicializando clientes Azure em modo MOCK.")
        _INSTANCE = AzureClients(vision=MockVisionClient(), text=MockTextAnalyticsClient(), mode="mock")
    return _INSTANCE
