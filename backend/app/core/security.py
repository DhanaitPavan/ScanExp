from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from typing import Literal

from fastapi import Response

from app.core.config import Settings


def generate_session_token() -> str:
    """Create a cryptographically strong opaque session token."""
    return secrets.token_urlsafe(32)


def hash_session_token(token: str, secret_key: str) -> str:
    """Hash session tokens with HMAC-SHA256 before storing in PostgreSQL."""
    return hmac.new(
        secret_key.encode("utf-8"),
        token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def verify_hashed_token(token: str, expected_hash: str, secret_key: str) -> bool:
    computed = hash_session_token(token, secret_key)
    return hmac.compare_digest(computed, expected_hash)


def hash_password(password: str) -> str:
    """Hash a user password with PBKDF2-HMAC-SHA256 and a random 16-byte salt."""
    salt = secrets.token_hex(16)
    iterations = 120_000
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str | None) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    if not stored_hash:
        return False
    try:
        scheme, iter_str, salt, expected_hex = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
    except ValueError:
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations)
    return hmac.compare_digest(dk.hex(), expected_hex)


def session_expiry(ttl_hours: int) -> datetime:
    return datetime.now(timezone.utc) + timedelta(hours=ttl_hours)


def set_session_cookie(response: Response, token: str, settings: Settings, expires_at: datetime) -> None:
    samesite: Literal["lax", "strict", "none"] = settings.session_cookie_samesite
    max_age = max(0, int((expires_at - datetime.now(timezone.utc)).total_seconds()))
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        max_age=max_age,
        expires=expires_at,
        path="/",
        domain=settings.session_cookie_domain or None,
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite=samesite,
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        domain=settings.session_cookie_domain or None,
        httponly=True,
        samesite=settings.session_cookie_samesite,
        secure=settings.session_cookie_secure,
    )
