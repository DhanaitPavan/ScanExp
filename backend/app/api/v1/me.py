from collections import Counter
from datetime import datetime, timedelta, timezone
import json

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.core.security import clear_session_cookie
from app.db.models.scan import Scan, ScanImage
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.auth import ProfileUpdateRequest, UserProfile, UserStatsResponse, WeeklyActivityPoint
from app.schemas.common import Category, Paginated
from app.schemas.scan import ScanSummary
from app.services.retention import processed_preview_key, purge_expired_images
from app.services.serializers import serialize_scan_detail, serialize_scan_summary
from app.services.storage import get_storage_backend

logger = get_logger("scanexp.me")
router = APIRouter(prefix="/me", tags=["account"])


@router.get("/profile", response_model=UserProfile)
async def get_my_profile(user: User = Depends(get_current_user)) -> UserProfile:
    return UserProfile(
        display_name=user.display_name,
        email=user.email,
        locale=user.locale,
        retention_days=user.retention_days,
    )


@router.put("/profile", response_model=UserProfile)
async def update_my_profile(
    body: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserProfile:
    retention_changed = (
        body.retention_days is not None and body.retention_days != user.retention_days
    )
    if body.display_name is not None:
        user.display_name = body.display_name.strip()
    if body.locale is not None:
        user.locale = body.locale.strip()
    if body.retention_days is not None:
        user.retention_days = body.retention_days
    if retention_changed:
        # The new period applies to photos already uploaded, not only future ones.
        stmt = (
            select(ScanImage)
            .join(Scan, Scan.id == ScanImage.scan_id)
            .where(Scan.owner_id == user.id, ScanImage.expires_at.is_not(None))
        )
        for image in (await db.execute(stmt)).scalars().all():
            image.expires_at = image.created_at + timedelta(days=user.retention_days)
    await db.commit()
    if retention_changed:
        await purge_expired_images(db, get_storage_backend(settings), owner_id=user.id)
    return UserProfile(
        display_name=user.display_name,
        email=user.email,
        locale=user.locale,
        retention_days=user.retention_days,
    )


@router.get("/scans", response_model=Paginated[ScanSummary])
async def list_my_scans(
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=200),
    category: Category | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Paginated[ScanSummary]:
    stmt = (
        select(Scan)
        .options(selectinload(Scan.images), selectinload(Scan.ingredients))
        .where(Scan.owner_id == user.id)
        .order_by(Scan.created_at.desc(), Scan.id.desc())
    )
    if category is not None:
        stmt = stmt.where(Scan.category == category)
    if q and q.strip():
        stmt = stmt.where(Scan.title.ilike(f"%{q.strip()}%"))

    offset = int(cursor) if cursor and cursor.isdigit() else 0
    rows = (await db.execute(stmt.offset(offset).limit(limit + 1))).scalars().all()
    has_more = len(rows) > limit
    page_rows = rows[:limit]
    next_cursor = str(offset + limit) if has_more else None
    return Paginated(
        items=[serialize_scan_summary(row) for row in page_rows],
        next_cursor=next_cursor,
    )


@router.get("/stats", response_model=UserStatsResponse)
async def get_my_stats(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserStatsResponse:
    stmt = select(Scan).where(Scan.owner_id == user.id)
    scans = (await db.execute(stmt)).scalars().all()

    concern_counts: Counter[str] = Counter(
        s.overall_concern for s in scans if s.status == "complete" and s.overall_concern
    )

    now = datetime.now(timezone.utc)
    # Build last 8 calendar-week buckets (Mon-Sun)
    current_week_start = (now - timedelta(days=now.weekday())).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    week_starts = [current_week_start - timedelta(weeks=offset) for offset in range(7, -1, -1)]
    week_counts: dict[datetime, int] = {ws: 0 for ws in week_starts}

    for scan in scans:
        created = scan.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        bucket = (created - timedelta(days=created.weekday())).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        if bucket in week_counts:
            week_counts[bucket] += 1

    weekly = [
        WeeklyActivityPoint(week=ws.strftime("%b %d"), scans=week_counts[ws])
        for ws in week_starts
    ]
    return UserStatsResponse(
        total_scans=len(scans),
        weekly_activity=weekly,
        concern_counts=dict(concern_counts),
    )


@router.get("/export")
async def export_my_data(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Export all profile, scan, extracted text, report, and Q&A records as JSON."""
    stmt = (
        select(Scan)
        .options(
            selectinload(Scan.images),
            selectinload(Scan.regions),
            selectinload(Scan.ingredients),
            selectinload(Scan.report),
            selectinload(Scan.questions),
        )
        .where(Scan.owner_id == user.id)
        .order_by(Scan.created_at.desc())
    )
    scans = (await db.execute(stmt)).scalars().all()
    export_payload = {
        "exportedAt": datetime.now(timezone.utc).isoformat(),
        "profile": {
            "userId": user.id,
            "displayName": user.display_name,
            "email": user.email,
            "locale": user.locale,
            "retentionDays": user.retention_days,
            "isAnonymous": user.is_anonymous,
        },
        "scans": [
            {
                **serialize_scan_detail(scan).model_dump(by_alias=True, mode="json"),
                "report": scan.report.payload if scan.report else None,
                "questions": [
                    {
                        "id": q.id,
                        "question": q.question,
                        "answer": q.answer,
                        "citationIds": list(q.citation_ids or []),
                        "refused": q.refused,
                        "reason": q.reason,
                        "createdAt": q.created_at.isoformat(),
                    }
                    for q in scan.questions
                ],
            }
            for scan in scans
        ],
    }
    body = json.dumps(export_payload, indent=2, ensure_ascii=False).encode("utf-8")
    return Response(
        content=body,
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="scanexp-data-export.json"'},
    )


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def delete_my_account(
    response: Response,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Hard-delete the user, all sessions, scans, reports, questions, and stored images."""
    stmt = select(Scan).options(selectinload(Scan.images)).where(Scan.owner_id == user.id)
    scans = (await db.execute(stmt)).scalars().all()
    storage_keys = [img.storage_key for scan in scans for img in scan.images]

    await db.delete(user)
    await db.commit()

    storage = get_storage_backend(settings)
    for key in storage_keys:
        storage.delete_object(key)
        storage.delete_object(processed_preview_key(key))

    clear_session_cookie(response, settings)
    logger.info("User account deleted", extra={"fields": {"images_removed": len(storage_keys)}})
    return Response(status_code=status.HTTP_204_NO_CONTENT)
