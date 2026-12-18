"""
FastAPI backend for the Company Websearch Agent.
Serves the Manual Form + Display UI and exposes the Serper search API endpoint.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from Websearch import CompanyLinksResult, SerperAPIError, SerperSearchClient

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(
    title="Company Websearch Agent",
    description="Extract official website, Instagram, Facebook, X, and LinkedIn URLs via Serper Search API.",
    version="1.0.0",
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class SearchRequest(BaseModel):
    company_name: str = Field(..., min_length=1, max_length=200)
    city: str = Field(default="", max_length=120)
    email: str = Field(default="", max_length=200)
    mode: Literal["single", "fast", "comprehensive"] = "single"
    api_key: str | None = Field(default=None, max_length=256)
    demo_mode: bool = False


class HealthResponse(BaseModel):
    status: str
    has_env_api_key: bool


@app.get("/", include_in_schema=False)
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    has_key = bool((os.getenv("SERPER_API_KEY") or "").strip())
    return HealthResponse(status="ok", has_env_api_key=has_key)


@app.post("/api/search", response_model=CompanyLinksResult)
async def search_company_links(payload: SearchRequest) -> CompanyLinksResult:
    company_name = payload.company_name.strip()
    if not company_name:
        raise HTTPException(status_code=400, detail="Company name is required.")

    client = SerperSearchClient(api_key=payload.api_key)
    try:
        return await client.search_company(
            company_name=company_name,
            city=payload.city.strip(),
            email=payload.email.strip(),
            mode=payload.mode,
            demo_mode=payload.demo_mode,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except SerperAPIError as exc:
        status = exc.status_code if exc.status_code in {400, 401, 403, 429} else 502
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Network error contacting Serper API: {exc}",
        ) from exc

if __name__ == "__main__":
    import uvicorn

    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("app:app", host=host, port=port, reload=True)