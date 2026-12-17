"""Every value the tests rely on, so they never read the developer's .env."""

import os
import tempfile
from pathlib import Path

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")

PASSWORD = "correct-password"
WRONG_PASSWORD = "wrong-password"
SEED_PASSWORD = "seed-password"
JWT_SECRET = "test-secret-that-is-at-least-32-characters"
EMAIL_DOMAIN = "example.com"
UNKNOWN_EMAIL = f"nobody@{EMAIL_DOMAIN}"

OLLAMA_URL = "http://ai.example.test:11434/"
OLLAMA_MODEL = "test-model"
OLLAMA_API_KEY = "test-ollama-key"
ANTHROPIC_MODEL = "claude-sonnet-5-5"
ANTHROPIC_API_KEY = "test-key"

MAX_SOURCES = 50
UPLOAD_DIR = Path(tempfile.gettempdir()) / "alygnr-test-uploads"

TEST_ENV = {
    "PROJECT_NAME": "ALYGNR",
    "API_V1_PREFIX": "/api/v1",
    "DATABASE_URL": TEST_DATABASE_URL or "postgresql+asyncpg://postgres@localhost:5432/not_used",
    "SEED_PASSWORD": SEED_PASSWORD,
    "JWT_SECRET": JWT_SECRET,
    "MFA_TOKEN_MINUTES": "5",
    "RESEND_CODE_SECONDS": "30",
    "MAX_CODE_RESENDS": "3",
    "SHOW_LOGIN_CODE": "true",
    "ACCESS_TOKEN_MINUTES": "15",
    "SHORT_SESSION_HOURS": "12",
    "REFRESH_TOKEN_DAYS": "7",
    "SESSION_MAX_DAYS": "30",
    "COOKIE_SECURE": "true",
    "MAX_LOGIN_FAILURES": "5",
    "LOGIN_LOCK_MINUTES": "15",
    "UPLOAD_DIR": str(UPLOAD_DIR),
    "MAX_UPLOAD_MB": "200",
    "MAX_SOURCES": str(MAX_SOURCES),
    "LLM_PROVIDER": "ollama",
    "OLLAMA_URL": OLLAMA_URL,
    "OLLAMA_MODEL": OLLAMA_MODEL,
    "OLLAMA_API_KEY": OLLAMA_API_KEY,
    "OLLAMA_TIMEOUT_SECONDS": "300",
    "OLLAMA_TEMPERATURE": "0.2",
    "OLLAMA_TOP_P": "0.9",
    "OLLAMA_CONTEXT_TOKENS": "16384",
    "OLLAMA_MAX_OUTPUT_TOKENS": "4096",
    "OLLAMA_KEEP_ALIVE": "10m",
    "OLLAMA_THINK": "false",
    "ANTHROPIC_MODEL": ANTHROPIC_MODEL,
    "ANTHROPIC_API_KEY": ANTHROPIC_API_KEY,
    "ANTHROPIC_TIMEOUT_SECONDS": "300",
    "ANTHROPIC_MAX_OUTPUT_TOKENS": "16000",
    "ANTHROPIC_EFFORT": "medium",
}
