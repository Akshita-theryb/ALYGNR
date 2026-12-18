import os
from dataclasses import dataclass, replace
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
CACHE_DIR = DATA_DIR / "cache"
FOUNDATION_DIR = DATA_DIR / "foundation"
REGISTRY_FILE = DATA_DIR / "documents.json"


def _flag(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in ("1", "true", "yes", "on")


# Who writes the summaries, evidences, foundation and answers. Embeddings always stay on Ollama.
OLLAMA = "ollama"
PROVIDERS = {
    OLLAMA: "Ollama (this PC)",
    "anthropic": "Claude (Anthropic)",
    "openai": "OpenAI",
    "google_genai": "Gemini (Google)",
}
_PROVIDER_ALIASES = {"claude": "anthropic", "gemini": "google_genai", "google": "google_genai"}
# Used when LLM_MODEL is not set. OpenAI and Gemini have none: their model names change often.
DEFAULT_MODELS = {"anthropic": "claude-sonnet-5-5"}


def normalise_provider(name: str) -> str:
    name = name.strip().lower()
    return _PROVIDER_ALIASES.get(name, name)


_PROVIDER = normalise_provider(os.getenv("LLM_PROVIDER", OLLAMA))


@dataclass(frozen=True)
class Settings:
    pinecone_api_key: str = os.getenv("PINECONE_API_KEY", "")
    pinecone_index: str = os.getenv("PINECONE_INDEX", "pdf-page-summaries")
    pinecone_cloud: str = os.getenv("PINECONE_CLOUD", "aws")
    pinecone_region: str = os.getenv("PINECONE_REGION", "us-east-1")
    pinecone_namespace: str = os.getenv("PINECONE_NAMESPACE", "pdf-agent")

    # Also store every vector in PostgreSQL with pgvector. Pinecone keeps working as before.
    pgvector_enabled: bool = _flag("PGVECTOR_ENABLED")
    pgvector_url: str = os.getenv("PGVECTOR_URL", "")
    pgvector_table: str = os.getenv("PGVECTOR_TABLE", "pdf_chunks")
    # Which database answers questions: "pinecone" or "pgvector". Both are written to.
    search_backend: str = os.getenv("SEARCH_BACKEND", "pinecone").strip().lower()

    ollama_host: str = os.getenv("OLLAMA_HOST", "http://localhost:11434")
    # LLM_PROVIDER: ollama (default), anthropic, openai or google_genai. The paid ones are called through
    # LangChain and need their API key in .env: ANTHROPIC_API_KEY, OPENAI_API_KEY or GOOGLE_API_KEY.
    llm_provider: str = _PROVIDER
    # The model that writes. LLM_MODEL wins; with Ollama it defaults to OLLAMA_LLM_MODEL.
    llm_model: str = (os.getenv("LLM_MODEL", "").strip()
                      or (os.getenv("OLLAMA_LLM_MODEL", "llama3.1") if _PROVIDER == OLLAMA
                          else DEFAULT_MODELS.get(_PROVIDER, "")))
    ollama_llm_model: str = os.getenv("OLLAMA_LLM_MODEL", "llama3.1")
    # With a paid provider: when a call still fails after its retries, use OLLAMA_LLM_MODEL on this PC.
    llm_fallback: bool = _flag("LLM_FALLBACK_TO_OLLAMA")
    llm_max_retries: int = int(os.getenv("LLM_MAX_RETRIES", "3"))
    llm_timeout: int = int(os.getenv("LLM_TIMEOUT", "120"))
    # Optional: an OpenAI-compatible server (Azure, OpenRouter, vLLM, ...) with LLM_PROVIDER=openai.
    llm_base_url: str = os.getenv("LLM_BASE_URL", "").strip()
    embed_model: str = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")

    chunk_size: int = int(os.getenv("CHUNK_SIZE", "800"))
    chunk_overlap: int = int(os.getenv("CHUNK_OVERLAP", "150"))

    # Describe photos and diagrams that contain no text with a vision model. Slow, so off by default.
    describe_images: bool = _flag("DESCRIBE_IMAGES")
    vision_model: str = os.getenv("OLLAMA_VISION_MODEL", "qwen3.8:27b")

    # OCR on another Ollama server with a vision model, instead of RapidOCR on this PC.
    # The pictures and scanned pages are then sent to that server.
    ocr_on_server: bool = _flag("OCR_ON_SERVER")
    ocr_server_host: str = os.getenv("OCR_SERVER_HOST", "")
    ocr_server_model: str = os.getenv("OCR_SERVER_MODEL", "qwen3.8-flash-next:125b-a6b-q4_K_M")
    ocr_num_ctx: int = int(os.getenv("OCR_NUM_CTX", "16384"))
    ocr_num_predict: int = int(os.getenv("OCR_NUM_PREDICT", "8192"))
    ocr_keep_alive: str = os.getenv("OCR_KEEP_ALIVE", "5m")
    # Seconds to wait for one image. After a timeout, RapidOCR on this PC reads the rest of the document.
    ocr_timeout: int = int(os.getenv("OCR_TIMEOUT", "120"))

    def with_overrides(self, **kwargs) -> "Settings":
        return replace(self, **{k: v for k, v in kwargs.items() if v not in (None, "")})
