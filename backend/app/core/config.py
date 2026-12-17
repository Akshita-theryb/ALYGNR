from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")

    PROJECT_NAME: str = "ALYGNR"
    API_V1_PREFIX: str = "/api/v1"
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/ALYGNR"
    SEED_PASSWORD: str | None = None
    JWT_SECRET: str = Field(min_length=32)
    MFA_TOKEN_MINUTES: int = 5
    RESEND_CODE_SECONDS: int = 30
    MAX_CODE_RESENDS: int = 3
    SHOW_LOGIN_CODE: bool = False
    ACCESS_TOKEN_MINUTES: int = 15
    REFRESH_TOKEN_DAYS: int = 7
    SHORT_SESSION_HOURS: int = 12
    SESSION_MAX_DAYS: int = 30
    COOKIE_SECURE: bool = True
    MAX_LOGIN_FAILURES: int = 5
    LOGIN_LOCK_MINUTES: int = 15
    UPLOAD_DIR: Path = BASE_DIR / "uploads"
    MAX_UPLOAD_MB: int = 200
    MAX_SOURCES: int = 50
    LLM_PROVIDER: Literal["ollama", "anthropic"] = "ollama"
    OLLAMA_URL: str | None = None
    OLLAMA_MODEL: str | None = None
    OLLAMA_API_KEY: str | None = None
    OLLAMA_TIMEOUT_SECONDS: int = 300
    OLLAMA_TEMPERATURE: float = 0.2
    OLLAMA_TOP_P: float = 0.9
    OLLAMA_CONTEXT_TOKENS: int = 16384
    OLLAMA_MAX_OUTPUT_TOKENS: int = 4096
    OLLAMA_KEEP_ALIVE: str = "10m"
    OLLAMA_THINK: bool = False
    ANTHROPIC_MODEL: str | None = None
    ANTHROPIC_API_KEY: str | None = None
    ANTHROPIC_TIMEOUT_SECONDS: int = 300
    ANTHROPIC_MAX_OUTPUT_TOKENS: int = 16000
    ANTHROPIC_EFFORT: Literal["low", "medium", "high", "xhigh", "max"] = "medium"


settings = Settings()
