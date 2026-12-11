from fastapi import APIRouter

from app.api.v1.endpoints import auth, foundation, health, sources

api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(
    foundation.router, prefix="/workspaces/{workspace_id}/foundation", tags=["foundation"]
)
api_router.include_router(
    sources.router, prefix="/workspaces/{workspace_id}/sources", tags=["sources"]
)
api_router.include_router(health.router, prefix="/health", tags=["health"])
