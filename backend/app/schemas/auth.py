from datetime import datetime

from pydantic import Field

from app.schemas.common import CamelModel


class RegisterRequest(CamelModel):
    display_name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=6, max_length=128)


class LoginRequest(CamelModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class SessionResponse(CamelModel):
    token: str
    expires_at: datetime
    user_id: str
    is_anonymous: bool


class AuthMeResponse(CamelModel):
    user_id: str
    display_name: str
    email: str | None = None
    is_anonymous: bool
    locale: str
    retention_days: int
    scan_count: int = 0
    free_scan_limit: int = 3


class UserProfile(CamelModel):
    display_name: str
    email: str | None = None
    locale: str
    retention_days: int


class ProfileUpdateRequest(CamelModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    locale: str | None = Field(default=None, min_length=2, max_length=16)
    retention_days: int | None = Field(default=None, ge=1, le=365)


class WeeklyActivityPoint(CamelModel):
    week: str
    scans: int


class UserStatsResponse(CamelModel):
    total_scans: int
    weekly_activity: list[WeeklyActivityPoint]
    concern_counts: dict[str, int]
