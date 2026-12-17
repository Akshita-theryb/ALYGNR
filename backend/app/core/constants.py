from datetime import timedelta

JWT_ALGORITHM = "HS256"
LOGIN_CODE_LENGTH = 6
REFRESH_SECRET_BYTES = 32
REFRESH_COOKIE = "refresh_token"
REFRESH_REUSE_GRACE = timedelta(seconds=30)

EMAIL_MAX_LENGTH = 320
PASSWORD_MAX_LENGTH = 1024
URL_MAX_LENGTH = 2048
FILE_NAME_MAX_LENGTH = 255
UPLOAD_NAME_MAX_LENGTH = 1024

LINK_PLATFORMS = (
    ("LinkedIn", ("linkedin.com",)),
    ("Instagram", ("instagram.com",)),
    ("Facebook", ("facebook.com", "fb.com")),
    ("X", ("x.com", "twitter.com")),
)

OLLAMA_CONNECT_TIMEOUT_SECONDS = 5
ANTHROPIC_FALLBACK_BETA = "server-side-fallback-2026-07-01"
