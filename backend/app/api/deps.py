from datetime import datetime, timezone

from fastapi import Depends, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import ProblemError
from app.core.security import hash_session_token
from app.db.models.user import User, UserSession
from app.db.session import get_db


def _extract_session_token(request: Request, settings: Settings) -> str | None:
    """Read session token from Authorization Bearer header first, then HttpOnly cookie."""
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token
    cookie_token = request.cookies.get(settings.session_cookie_name)
    if cookie_token:
        return cookie_token.strip()
    return None


async def get_current_session(
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> tuple[User, UserSession]:
    token = _extract_session_token(request, settings)
    if not token:
        raise ProblemError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            title="Authentication required",
            detail="Create a session via POST /v1/auth/session before accessing this resource.",
            code="unauthorized",
        )

    token_hash = hash_session_token(token, settings.secret_key)
    stmt = (
        select(UserSession, User)
        .join(User, User.id == UserSession.user_id)
        .where(UserSession.token_hash == token_hash)
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        raise ProblemError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            title="Invalid session",
            detail="Your session token is invalid or has been revoked.",
            code="invalid_session",
        )

    session, user = row
    now = datetime.now(timezone.utc)
    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if session.revoked_at is not None or expires_at <= now:
        raise ProblemError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            title="Session expired",
            detail="Your session has expired. Please start a new session.",
            code="session_expired",
        )

    session.last_seen_at = now
    await db.commit()
    return user, session


async def get_current_user(
    auth: tuple[User, UserSession] = Depends(get_current_session),
) -> User:
    return auth[0]
