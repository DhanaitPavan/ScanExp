from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.scan import IdempotencyRecord


async def get_idempotent_response(
    db: AsyncSession,
    *,
    owner_id: str,
    method: str,
    path: str,
    idempotency_key: str | None,
) -> IdempotencyRecord | None:
    if not idempotency_key:
        return None
    stmt = select(IdempotencyRecord).where(
        IdempotencyRecord.owner_id == owner_id,
        IdempotencyRecord.method == method.upper(),
        IdempotencyRecord.path == path,
        IdempotencyRecord.idempotency_key == idempotency_key[:128],
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def store_idempotent_response(
    db: AsyncSession,
    *,
    owner_id: str,
    method: str,
    path: str,
    idempotency_key: str | None,
    status_code: int,
    response_body: dict[str, Any],
) -> None:
    if not idempotency_key:
        return
    record = IdempotencyRecord(
        owner_id=owner_id,
        method=method.upper(),
        path=path,
        idempotency_key=idempotency_key[:128],
        status_code=status_code,
        response_body=response_body,
    )
    db.add(record)
