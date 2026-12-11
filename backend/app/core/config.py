from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")

    PROJECT_NAME: str = "ALYGNR"
    API_V1_PREFIX: str = "/api/v1"
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/ALYGNR"
    SEED_PASSWORD: str | None = None
    MFA_CODE: str | None = None
    JWT_SECRET: str = Field(min_length=32)
    MFA_TOKEN_MINUTES: int = 5
    ACCESS_TOKEN_MINUTES: int = 15
    REFRESH_TOKEN_DAYS: int = 7
    SESSION_MAX_DAYS: int = 30
    COOKIE_SECURE: bool = True
    MAX_LOGIN_FAILURES: int = 5
    LOGIN_LOCK_MINUTES: int = 15
    UPLOAD_DIR: Path = BASE_DIR / "uploads"
    MAX_UPLOAD_MB: int = 200
    MAX_SOURCES: int = 50
    OLLAMA_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "qwen3.6:latest"
    OLLAMA_API_KEY: str | None = None
    OLLAMA_TIMEOUT_SECONDS: int = 300
    OLLAMA_TEMPERATURE: float = 0.2
    OLLAMA_TOP_P: float = 0.9
    OLLAMA_CONTEXT_TOKENS: int = 16384
    OLLAMA_MAX_OUTPUT_TOKENS: int = 4096
    OLLAMA_KEEP_ALIVE: str = "10m"
    OLLAMA_THINK: bool = False


settings = Settings()
