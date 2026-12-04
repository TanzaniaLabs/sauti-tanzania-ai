"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Sauti Tanzania AI"
    APP_ENV: str = "development"
    DEBUG: bool = True
    SECRET_KEY: str = "dev-only-secret-key-change-in-production-32chars"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120
    ALLOWED_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./sauti_tanzania.db"

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"
    USE_IN_MEMORY_REDIS_FALLBACK: bool = True

    # Storage (S3-compatible + encrypted local fallback)
    S3_ENDPOINT_URL: str = "http://localhost:9000"
    S3_BUCKET_NAME: str = "sauti-tanzania-audio"
    S3_ACCESS_KEY_ID: str = ""
    S3_SECRET_ACCESS_KEY: str = ""
    S3_REGION: str = "af-south-1"
    LOCAL_STORAGE_PATH: str = "./storage/audio"
    AUDIO_ENCRYPTION_KEY: str = ""

    # ASR
    ASR_DEFAULT_ENGINE: str = "whisper"
    ASR_WHISPER_MODEL: str = "openai/whisper-small"
    ASR_SAUTI_MODEL: str = "sauti/swahili-asr-baseline"
    ASR_DVOICE_MODEL: str = "dvoice/swahili-asr"
    ASR_DEVICE: str = "cpu"
    HF_TOKEN: str = ""

    # LLM
    LLM_PROVIDER: str = "tanzanian_hybrid"
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = ""
    LLM_MODEL: str = "gpt-4o-mini"

    # TTS
    TTS_PROVIDER: str = "tanzanian_prosody"
    TTS_API_KEY: str = ""
    TTS_DEFAULT_VOICE: str = "tz-dar-amina-v1"
    TTS_DEFAULT_SPEED: float = 1.0

    # Security & Tanzanian PDPA
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 120
    DEFAULT_DATA_RETENTION_DAYS: int = 365
    ENFORCE_PDPA_CONSENT: bool = True

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
