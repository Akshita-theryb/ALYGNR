from fastapi import APIRouter

from app.services.llm.provider import get_llm

router = APIRouter()


@router.get("")
async def health_check() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/llm")
async def llm_check() -> dict[str, str]:
    await get_llm().check()
    return {"status": "ok"}
