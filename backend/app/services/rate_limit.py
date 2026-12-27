"""Sliding-window request limits backed by the database."""

from datetime import timedelta
import hashlib
import hmac
import ipaddress

from fastapi import Depends, Request, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.core.errors import ProblemError
from app.db.base import utcnow
from app.db.models.rate_limit import RateLimitHit
from app.db.models.user import User
from app.db.session import get_db

# Longest window used anywhere; older rows can be discarded.
MAX_WINDOW_SECONDS = 24 * 3600


def client_ip(request: Request, settings: Settings) -> str:
    """Return the caller's address, preferring the header the trusted edge proxy sets."""
    value = ""
    header = settings.client_ip_header.strip().lower()
    if header:
        value = request.headers.get(header, "").strip()
    if not value:
        value = request.client.host if request.client else "unknown"
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return value[:64]
    if address.version == 6:
        # One subscriber usually holds a whole /64, so count it as one caller.
        return str(ipaddress.ip_network(f"{address}/64", strict=False))
    return str(address)


async def enforce_rate_limit(
    db: AsyncSession,
    settings: Settings,
    *,
    scope: str,
    subject: str,
    limit: int,
    window_seconds: int,
) -> None:
    """Count this request and raise 429 once `limit` is exceeded inside the window.

    Commits `db`, so call it before making any other changes in the request.
    The hit is committed before counting, so parallel requests cannot all slip through.
    """
    if not settings.rate_limit_enabled:
        return

    # Hashed so that IP addresses and emails are never stored in this table.
    digest = hmac.new(
        settings.secret_key.encode("utf-8"), subject.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    bucket = f"{scope}:{digest}"

    hit = RateLimitHit(bucket=bucket)
    db.add(hit)
    await db.commit()

    since = utcnow() - timedelta(seconds=window_seconds)
    count = (
        await db.execute(
            select(func.count(RateLimitHit.id)).where(
                RateLimitHit.bucket == bucket,
                RateLimitHit.created_at > since,
            )
        )
    ).scalar_one()

    if count > limit:
        # Rejected requests do not count, so retrying never extends the block.
        await db.delete(hit)
        await db.commit()
        raise ProblemError(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            title="Too many requests",
            detail="Too many attempts in a short time. Please wait a while and try again.",
            code="rate_limited",
        )


async def purge_old_hits(db: AsyncSession) -> None:
    cutoff = utcnow() - timedelta(seconds=MAX_WINDOW_SECONDS)
    await db.execute(delete(RateLimitHit).where(RateLimitHit.created_at <= cutoff))
    await db.commit()


async def limit_ai_requests(
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    """Dependency for endpoints that call a paid AI model."""
    await enforce_rate_limit(
        db,
        settings,
        scope="ai-user",
        subject=user.id,
        limit=settings.rate_limit_ai_per_user_hour,
        window_seconds=3600,
    )
    await enforce_rate_limit(
        db,
        settings,
        scope="ai-ip",
        subject=client_ip(request, settings),
        limit=settings.rate_limit_ai_per_ip_hour,
        window_seconds=3600,
    )


async def limit_retrieval_requests(
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    """Dependency for endpoints that fan out to external evidence sources."""
    await enforce_rate_limit(
        db,
        settings,
        scope="retrieval-ip",
        subject=client_ip(request, settings),
        limit=settings.rate_limit_retrieval_per_ip_hour,
        window_seconds=3600,
    )
