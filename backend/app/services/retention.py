"""Delete label photos once their retention period has passed."""

import asyncio
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.logging import get_logger
from app.db.base import utcnow
from app.db.models.scan import Scan, ScanImage
from app.db.session import get_session_factory
from app.services.rate_limit import purge_old_hits
from app.services.storage import StorageBackend, get_storage_backend

logger = get_logger("scanexp.retention")

EXPIRED_FLAG = "expired"


def processed_preview_key(storage_key: str) -> str:
    return f"{storage_key}.preview.png"


def is_expired(image: ScanImage, now: datetime | None = None) -> bool:
    """True once a photo is past its retention date, whether or not it is purged yet."""
    if EXPIRED_FLAG in (image.quality_flags or []):
        return True
    expires_at = image.expires_at
    if expires_at is None:
        return False
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return expires_at <= (now or utcnow())


async def purge_expired_images(
    db: AsyncSession,
    storage: StorageBackend,
    *,
    owner_id: str | None = None,
    batch_size: int = 200,
) -> int:
    """Remove the files for expired photos. Extracted text and reports are kept.

    A purged row is marked with `expires_at = NULL` and the "expired" flag.
    """
    now = utcnow()
    purged = 0
    failed: set[str] = set()
    while True:
        stmt = select(ScanImage).where(
            ScanImage.expires_at.is_not(None),
            ScanImage.expires_at <= now,
        )
        if owner_id is not None:
            stmt = stmt.join(Scan, Scan.id == ScanImage.scan_id).where(Scan.owner_id == owner_id)
        if failed:
            stmt = stmt.where(ScanImage.id.not_in(failed))
        images = (await db.execute(stmt.limit(batch_size))).scalars().all()
        if not images:
            return purged

        for image in images:
            try:
                storage.delete_object(image.storage_key)
                storage.delete_object(processed_preview_key(image.storage_key))
            except Exception as exc:
                failed.add(image.id)
                logger.warning(
                    "Could not delete an expired photo",
                    extra={"fields": {"image_id": image.id, "error": exc.__class__.__name__}},
                )
                continue
            image.uploaded = False
            image.expires_at = None
            image.quality_flags = [EXPIRED_FLAG]
            purged += 1
        await db.commit()


async def run_maintenance_loop(settings: Settings) -> None:
    """Run at startup and then on an interval for as long as the API is up."""
    while True:
        try:
            async with get_session_factory()() as db:
                purged = await purge_expired_images(db, get_storage_backend(settings))
                await purge_old_hits(db)
            if purged:
                logger.info("Expired photos deleted", extra={"fields": {"count": purged}})
        except Exception as exc:
            logger.warning("Maintenance run failed", extra={"fields": {"error": exc.__class__.__name__}})
        await asyncio.sleep(settings.maintenance_interval_seconds)
