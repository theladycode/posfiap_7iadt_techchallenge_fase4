"""Stubs deterministicos com a mesma interface dos clientes Azure reais.

Permite rodar a aplicacao em CI ou ambientes offline. As respostas sao
geradas a partir de heuristicas locais para que demos e testes funcionem
sem credenciais.
"""

from __future__ import annotations

import hashlib
from typing import Any


def _hash_int(data: bytes | str, mod: int = 100) -> int:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return int(hashlib.sha256(raw).hexdigest(), 16) % mod


class MockVisionClient:
    """Imita Computer Vision Service.

    `describe_image` devolve uma descricao gerica + tags artificiais.
    Util apenas para validar que o caminho de chamada funciona.
    """

    def describe_image(self, image_bytes: bytes) -> dict[str, Any]:
        idx = _hash_int(image_bytes, mod=4)
        captions = [
            "vista clinica generica",
            "ambiente hospitalar",
            "instrumental medico em primeiro plano",
            "consulta em curso",
        ]
        return {
            "captions": [{"text": captions[idx], "confidence": 0.62 + 0.05 * idx}],
            "tags": ["clinica", "hospital", "medico", "atendimento"],
            "_source": "mock",
        }

    def analyze_tags(self, image_bytes: bytes) -> dict[str, Any]:
        base = ["pessoa", "tecido", "luz", "instrumental"]
        return {
            "tags": [
                {"name": name, "confidence": round(0.55 + 0.1 * i, 2)}
                for i, name in enumerate(base)
            ],
            "_source": "mock",
        }


class MockTextAnalyticsClient:
    """Imita Text Analytics. Heuristica simples baseada em palavras-chave."""

    _NEG_WORDS = ("medo", "triste", "sozinha", "dor", "violenc", "matar", "morrer")
    _POS_WORDS = ("feliz", "tranquila", "bem", "esperanca", "apoio")

    def detect_language(self, text: str) -> dict[str, Any]:
        return {"language": "pt", "confidence": 0.95, "_source": "mock"}

    def analyze_sentiment(self, text: str) -> dict[str, Any]:
        lower = text.lower()
        neg = sum(lower.count(w) for w in self._NEG_WORDS)
        pos = sum(lower.count(w) for w in self._POS_WORDS)
        total = max(neg + pos, 1)
        n_score = neg / total
        p_score = pos / total
        neutral = max(0.0, 1.0 - n_score - p_score)
        if neg > pos:
            sentiment = "negative"
        elif pos > neg:
            sentiment = "positive"
        else:
            sentiment = "neutral"
        return {
            "sentiment": sentiment,
            "scores": {
                "positive": round(p_score, 3),
                "neutral": round(neutral, 3),
                "negative": round(n_score, 3),
            },
            "_source": "mock",
        }

    def extract_key_phrases(self, text: str) -> list[str]:
        words = [w.strip(",.;:!?\"()[]") for w in text.lower().split()]
        seen: dict[str, None] = {}
        for w in words:
            if len(w) >= 5 and w not in seen:
                seen[w] = None
            if len(seen) >= 8:
                break
        return list(seen.keys())
