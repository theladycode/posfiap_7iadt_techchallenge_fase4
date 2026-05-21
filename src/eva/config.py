"""Configuracao central via variaveis de ambiente."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    azure_mode: Literal["mock", "real"] = Field(default="mock", alias="EVA_AZURE_MODE")
    azure_vision_endpoint: str = Field(default="", alias="AZURE_VISION_ENDPOINT")
    azure_vision_key: str = Field(default="", alias="AZURE_VISION_KEY")
    azure_text_endpoint: str = Field(default="", alias="AZURE_TEXT_ENDPOINT")
    azure_text_key: str = Field(default="", alias="AZURE_TEXT_KEY")
    azure_speech_region: str = Field(default="", alias="AZURE_SPEECH_REGION")
    azure_speech_key: str = Field(default="", alias="AZURE_SPEECH_KEY")

    yolo_weights: str = Field(default="yolov8n.pt", alias="EVA_YOLO_WEIGHTS")
    yolo_confidence: float = Field(default=0.35, alias="EVA_YOLO_CONFIDENCE")

    max_video_mb: int = Field(default=200, alias="EVA_MAX_VIDEO_MB")
    max_text_kb: int = Field(default=512, alias="EVA_MAX_TEXT_KB")

    data_dir: Path = Field(default=Path("./data"), alias="EVA_DATA_DIR")
    report_dir: Path = Field(default=Path("./data/reports"), alias="EVA_REPORT_DIR")
    audit_log: Path = Field(default=Path("./data/audit.log"), alias="EVA_AUDIT_LOG")

    alert_webhook_url: str = Field(default="", alias="EVA_ALERT_WEBHOOK_URL")

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.report_dir.mkdir(parents=True, exist_ok=True)
        self.audit_log.parent.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings
