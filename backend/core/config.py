from __future__ import annotations

from pathlib import Path
from typing import List

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Database
    DATABASE_URL: str = "postgresql+asyncpg://mammo:mammo@localhost:5432/mammocopilot"

    # MinIO (S3-compatible object storage)
    MINIO_ENDPOINT: str = "localhost:9000"
    MINIO_ACCESS_KEY: str = "minioadmin"
    MINIO_SECRET_KEY: str = "minioadmin"
    MINIO_BUCKET: str = "dicom-images"
    MINIO_SECURE: bool = False

    # Orthanc (DICOM archive)
    ORTHANC_URL: str = "http://localhost:8042"
    ORTHANC_USERNAME: str = "orthanc"
    ORTHANC_PASSWORD: str = "orthanc"

    # LLM — Main: DeepSeek V4 Flash (OpenAI SDK compatible)
    DEEPSEEK_API_KEY: str = ""
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com"
    DEEPSEEK_MODEL: str = "deepseek-v4-flash"

    # LLM — Fallback: 通义千问 (Qwen) external API
    LLM_API_KEY: str = ""
    LLM_ENDPOINT: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    LLM_MODEL: str = "qwen-plus"

    # RAG Knowledge Base — Cloud embedding API (SiliconFlow)
    SILICONFLOW_API_KEY: str = ""
    SILICONFLOW_BASE_URL: str = "https://api.siliconflow.cn/v1"
    SILICONFLOW_EMBEDDING_MODEL: str = "Qwen/Qwen3-Embedding-4B"
    KB_PERSIST_PATH: str = "./data/knowledge_base"

    # Model checkpoints
    MODEL_CHECKPOINT_DIR: str = "models/checkpoints"
    LASGAM_CHECKPOINT: str = "models/checkpoints/lasgam/lasgam_best.pth"
    DFFDG_CHECKPOINT: str = "models/checkpoints/dffdg/dffdg_best.pth"

    # Security
    SECRET_KEY: str = "change-me"
    CORS_ORIGINS_RAW: str = Field(
        default="http://localhost:3000,http://localhost:5173",
        alias="CORS_ORIGINS",
    )

    # Logging
    LOG_LEVEL: str = "INFO"
    DEBUG: bool = False

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=False,
        extra="ignore",
    )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def CORS_ORIGINS(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS_RAW.split(",") if origin.strip()]


settings = Settings()
