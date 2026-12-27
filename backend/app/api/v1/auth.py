from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import _extract_session_token, get_current_session
from app.core.config import Settings, get_settings
from app.core.errors import ProblemError
from app.core.security import (
    clear_session_cookie,
    generate_session_token,
    hash_password,
    hash_session_token,
    session_expiry,
    set_session_cookie,
    verify_password,
)
from app.db.models.scan import Scan
from app.db.models.user import User, UserSession
from app.db.session import get_db
from app.schemas.auth import AuthMeResponse, LoginRequest, RegisterRequest, SessionResponse
from app.services.rate_limit import client_ip, enforce_rate_limit

FREE_GUEST_SCAN_LIMIT = 3

router = APIRouter(prefix="/auth", tags=["auth"])


async def _issue_session(
    *,
    db: AsyncSession,
    response: Response,
    settings: Settings,
    user: User,
) -> SessionResponse:
    raw_token = generate_session_token()
    expires_at = session_expiry(settings.session_ttl_hours)
    session = UserSession(
        user_id=user.id,
        token_hash=hash_session_token(raw_token, settings.secret_key),
        expires_at=expires_at,
        last_seen_at=datetime.now(timezone.utc),
    )
    db.add(session)
    await db.commit()
    set_session_cookie(response, raw_token, settings, expires_at)
    return SessionResponse(
        token=raw_token,
        expires_at=expires_at,
        user_id=user.id,
        is_anonymous=user.is_anonymous,
    )


@router.post("/session", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
async def create_anonymous_session(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SessionResponse:
    """Create an anonymous user session with both HttpOnly cookie and bearer token."""
    await enforce_rate_limit(
        db,
        settings,
        scope="session-ip",
        subject=client_ip(request, settings),
        limit=settings.rate_limit_sessions_per_ip_hour,
        window_seconds=3600,
    )
    user = User(
        display_name="Guest User",
        is_anonymous=True,
        locale="en",
        retention_days=settings.default_retention_days,
    )
    db.add(user)
    await db.flush()
    return await _issue_session(db=db, response=response, settings=settings, user=user)


@router.post("/register", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
async def register_user(
    body: RegisterRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SessionResponse:
    """Register a new account (or upgrade the caller's current anonymous guest session)."""
    await enforce_rate_limit(
        db,
        settings,
        scope="register-ip",
        subject=client_ip(request, settings),
        limit=settings.rate_limit_register_per_ip_hour,
        window_seconds=3600,
    )
    email = body.email.strip().lower()
    if "@" not in email or "." not in email.split("@", 1)[-1]:
        raise ProblemError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            title="Invalid email",
            detail="Please enter a valid email address.",
            code="invalid_email",
        )

    existing = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if existing is not None:
        raise ProblemError(
            status_code=status.HTTP_409_CONFLICT,
            title="Account already exists",
            detail="An account with this email already exists. Please sign in instead.",
            code="email_already_exists",
        )

    user: User | None = None
    token = _extract_session_token(request, settings)
    if token:
        token_hash = hash_session_token(token, settings.secret_key)
        row = (
            await db.execute(
                select(UserSession, User)
                .join(User, User.id == UserSession.user_id)
                .where(UserSession.token_hash == token_hash, UserSession.revoked_at.is_(None))
            )
        ).first()
        if row is not None and row[1].is_anonymous:
            user = row[1]

    if user is None:
        user = User(
            display_name=body.display_name.strip(),
            email=email,
            password_hash=hash_password(body.password),
            is_anonymous=False,
            locale="en",
            retention_days=settings.default_retention_days,
        )
        db.add(user)
        await db.flush()
    else:
        user.display_name = body.display_name.strip()
        user.email = email
        user.password_hash = hash_password(body.password)
        user.is_anonymous = False
        await db.flush()

    return await _issue_session(db=db, response=response, settings=settings, user=user)


@router.post("/login", response_model=SessionResponse)
async def login_user(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SessionResponse:
    """Sign in to an existing account and switch to that user's own history."""
    email = body.email.strip().lower()
    ip = client_ip(request, settings)
    for scope, subject, limit, window in (
        ("login-ip", ip, settings.rate_limit_login_per_ip_15m, 900),
        ("login-ip-email", f"{ip}|{email}", settings.rate_limit_login_per_ip_email_15m, 900),
        ("login-email", email, settings.rate_limit_login_per_email_hour, 3600),
    ):
        await enforce_rate_limit(
            db, settings, scope=scope, subject=subject, limit=limit, window_seconds=window
        )
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None or not verify_password(body.password, user.password_hash):
        raise ProblemError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            title="Invalid credentials",
            detail="Incorrect email or password.",
            code="invalid_credentials",
        )
    return await _issue_session(db=db, response=response, settings=settings, user=user)


@router.get("/me", response_model=AuthMeResponse)
async def get_auth_me(
    auth: tuple[User, UserSession] = Depends(get_current_session),
    db: AsyncSession = Depends(get_db),
) -> AuthMeResponse:
    user, _ = auth
    scan_count = int(
        (await db.execute(select(func.count(Scan.id)).where(Scan.owner_id == user.id))).scalar_one() or 0
    )
    return AuthMeResponse(
        user_id=user.id,
        display_name=user.display_name,
        email=user.email,
        is_anonymous=user.is_anonymous,
        locale=user.locale,
        retention_days=user.retention_days,
        # Guests see scans used, which deleting a scan does not give back.
        scan_count=max(scan_count, user.guest_scans_used) if user.is_anonymous else scan_count,
        free_scan_limit=FREE_GUEST_SCAN_LIMIT,
    )


@router.delete("/session", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_session(
    response: Response,
    auth: tuple[User, UserSession] = Depends(get_current_session),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    _, session = auth
    session.revoked_at = datetime.now(timezone.utc)
    await db.commit()
    clear_session_cookie(response, settings)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
