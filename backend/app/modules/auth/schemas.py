from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)


class TokenRequest(BaseModel):
    token: str


class ResetPasswordRequest(BaseModel):
    token: str
    password: str = Field(min_length=8)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class MfaVerifyRequest(BaseModel):
    code: str = Field(min_length=6, max_length=8)


class UserPublic(BaseModel):
    id: UUID
    email: EmailStr
    full_name: str
    phone: str | None
    email_verified_at: datetime | None
    mfa_enabled: bool
    is_active: bool

    model_config = {"from_attributes": True}


class LoginResponse(BaseModel):
    user: UserPublic | None = None
    mfa_required: bool = False


class SessionPublic(BaseModel):
    id: UUID
    ip_address: str | None
    user_agent: str | None
    created_at: datetime
    expires_at: datetime
    last_seen_at: datetime | None
    current: bool = False

    model_config = {"from_attributes": True}


class MfaEnrollResponse(BaseModel):
    secret: str
    otpauth_url: str


class MessageResponse(BaseModel):
    message: str
    dev_token: str | None = None
