import uuid

from pydantic import BaseModel, Field

from app.schemas.workflow import FoundationProgress


class LoginRequest(BaseModel):
    email: str = Field(max_length=320, pattern=r"^[^\s@\x00]+@[^\s@\x00]+$")
    password: str = Field(min_length=1, max_length=1024)


class MfaRequired(BaseModel):
    mfa_token: str
    expires_in: int


class VerifyCodeRequest(BaseModel):
    mfa_token: str
    code: str = Field(pattern=r"^[0-9]{6}$")


class AccessToken(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class Membership(BaseModel):
    role: str
    workspace_id: uuid.UUID | None
    workspace_name: str | None
    foundation: FoundationProgress | None


class CurrentUser(BaseModel):
    id: uuid.UUID
    full_name: str
    email: str
    memberships: list[Membership]
