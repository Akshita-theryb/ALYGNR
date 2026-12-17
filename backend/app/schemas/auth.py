import uuid

from pydantic import BaseModel, Field

from app.core.constants import EMAIL_MAX_LENGTH, LOGIN_CODE_LENGTH, PASSWORD_MAX_LENGTH
from app.schemas.workflow import FoundationProgress


class LoginRequest(BaseModel):
    email: str = Field(max_length=EMAIL_MAX_LENGTH, pattern=r"^[^\s@\x00]+@[^\s@\x00]+$")
    password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)


class MfaRequired(BaseModel):
    mfa_token: str
    expires_in: int
    resend_in: int
    code: str | None


class ResendCodeRequest(BaseModel):
    mfa_token: str


class VerifyCodeRequest(BaseModel):
    mfa_token: str
    code: str = Field(pattern=rf"^[0-9]{{{LOGIN_CODE_LENGTH}}}$")
    remember_me: bool = False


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
