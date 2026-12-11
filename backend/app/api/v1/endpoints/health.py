from fastapi import APIRouter

from app.services import ollama

router = APIRouter()


@router.get("")
async def health_check() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ollama")
async def ollama_check() -> dict[str, str]:
    await ollama.check_model()
    return {"status": "ok"}
