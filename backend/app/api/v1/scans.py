import asyncio
from datetime import datetime, timedelta, timezone
import uuid

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.analysis.engine import AnalysisEngine
from app.analysis.llm_provider import get_llm_provider
from app.api.deps import get_current_user
from app.api.v1.auth import FREE_GUEST_SCAN_LIMIT
from app.core.config import Settings, get_settings
from app.core.errors import ProblemError
from app.core.logging import get_logger
from app.db.models.report import FollowUpQuestion, Report
from app.db.models.scan import ParsedIngredient, Scan, ScanImage, TextRegion
from app.db.models.user import User
from app.db.session import get_db
from app.retrieval.orchestrator import RetrievalOrchestrator
from app.schemas.report import (
    FollowUpQuestionListResponse,
    FollowUpQuestionRequest,
    FollowUpQuestionResponse,
    Report as ReportSchema,
)
from app.pipeline.ingredient_catalog import CATALOG_BY_ID
from app.pipeline.ingredient_identifier import identify_and_classify_regions
from app.retrieval.base import SourceQuery
from app.schemas.scan import (
    AnalyzeRequest,
    AnalyzeResponse,
    ChatMessageSchema,
    ChatRequest,
    CompleteImageUploadResponse,
    ConfirmIngredientsRequest,
    CreateScanRequest,
    CreateScanResponse,
    IdentifyIngredientsResponse,
    ManualTextRequest,
    ManualTextResponse,
    OcrProcessResponse,
    ParsedIngredientsResponse,
    RegisteredImageTarget,
    RegisterImagesRequest,
    RegisterImagesResponse,
    ScanChatResponse,
    ScanDetail,
    ScanRegionsResponse,
    TextRegionSchema,
    UpdateCategoryRequest,
    UpdateRegionTextRequest,
    UploadLimits,
)
from app.services.idempotency import get_idempotent_response, store_idempotent_response
from app.services.ocr_service import (
    processed_preview_key,
    reparse_scan_ingredients,
    run_ocr_for_scan,
)
from app.services.serializers import (
    serialize_ingredient,
    serialize_ingredient_groups,
    serialize_region,
    serialize_scan_detail,
)
from app.services.sse import broker
from app.services.storage import (
    get_storage_backend,
    validate_image_metadata,
    validate_uploaded_bytes,
    verify_upload_token,
)

logger = get_logger("scanexp.scans")
router = APIRouter(prefix="/scans", tags=["scans"])


def get_analysis_engine(settings: Settings = Depends(get_settings)) -> AnalysisEngine:
    return AnalysisEngine(
        settings=settings,
        orchestrator=RetrievalOrchestrator(settings=settings),
    )

_PIPELINE_STAGE_MAP = {
    "created": "uploading",
    "uploaded": "reading",
    "ocr_done": "reading",
    "segmented": "identifying",
    "normalized": "identifying",
    "confirmed": "retrieving",
    "retrieved": "analysing",
    "analysed": "writing",
    "validated": "writing",
    "reported": "writing",
}


async def _load_owned_scan(
    db: AsyncSession,
    scan_id: str,
    owner_id: str,
    *,
    with_children: bool = True,
    populate_existing: bool = False,
) -> Scan:
    stmt = select(Scan).where(Scan.id == scan_id)
    if populate_existing:
        stmt = stmt.execution_options(populate_existing=True)
    if with_children:
        stmt = stmt.options(
            selectinload(Scan.images),
            selectinload(Scan.regions),
            selectinload(Scan.ingredients),
            selectinload(Scan.report),
        )
    scan = (await db.execute(stmt)).scalar_one_or_none()
    if scan is None or scan.owner_id != owner_id:
        raise ProblemError(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Scan not found",
            detail="No scan with this identifier exists for the current session.",
            code="scan_not_found",
        )
    return scan


@router.post("", response_model=CreateScanResponse, status_code=status.HTTP_201_CREATED)
async def create_scan(
    body: CreateScanRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    existing = await get_idempotent_response(
        db,
        owner_id=user.id,
        method="POST",
        path=request.url.path,
        idempotency_key=idempotency_key,
    )
    if existing is not None:
        return JSONResponse(status_code=existing.status_code, content=existing.response_body)

    if user.is_anonymous:
        guest_scan_count = int(
            (await db.execute(select(func.count(Scan.id)).where(Scan.owner_id == user.id))).scalar_one() or 0
        )
        if guest_scan_count >= FREE_GUEST_SCAN_LIMIT:
            raise ProblemError(
                status_code=status.HTTP_403_FORBIDDEN,
                title="Sign up required after 3 free scans",
                detail=(
                    f"You have used all {FREE_GUEST_SCAN_LIMIT} free guest scans. "
                    "Please create a free account or sign in to continue scanning and keep your own history."
                ),
                code="auth_required_after_limit",
            )

    category = body.category or "other"
    category_source = "user" if body.category else "auto"
    title = (body.title or "").strip() or "Untitled scan"

    scan = Scan(
        owner_id=user.id,
        title=title,
        category=category,
        category_source=category_source,
        locale=body.locale,
        status="created",
        pipeline_state="created",
    )
    db.add(scan)
    await db.flush()

    payload = CreateScanResponse(
        scan_id=scan.id,
        status="created",
        upload_limits=UploadLimits(
            max_images=settings.max_upload_images_per_scan,
            max_bytes=settings.max_upload_bytes,
        ),
    )
    response_body = payload.model_dump(by_alias=True, mode="json")
    await store_idempotent_response(
        db,
        owner_id=user.id,
        method="POST",
        path=request.url.path,
        idempotency_key=idempotency_key,
        status_code=status.HTTP_201_CREATED,
        response_body=response_body,
    )
    await db.commit()
    logger.info("Scan created", extra={"fields": {"scan_id": scan.id, "category": category}})
    return JSONResponse(status_code=status.HTTP_201_CREATED, content=response_body)


@router.post("/{scan_id}/images", response_model=RegisterImagesResponse, status_code=status.HTTP_201_CREATED)
async def register_scan_images(
    scan_id: str,
    body: RegisterImagesRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RegisterImagesResponse:
    scan = await _load_owned_scan(db, scan_id, user.id)
    total_after = len(scan.images) + len(body.images)
    if total_after > settings.max_upload_images_per_scan:
        raise ProblemError(
            status_code=status.HTTP_400_BAD_REQUEST,
            title="Too many images",
            detail=f"A scan supports at most {settings.max_upload_images_per_scan} images.",
            code="too_many_images",
        )

    storage = get_storage_backend(settings)
    base_url = str(request.base_url).rstrip("/")
    start_page = len(scan.images) + 1
    expires_at = datetime.now(timezone.utc) + timedelta(days=user.retention_days)
    targets: list[RegisteredImageTarget] = []

    for offset, item in enumerate(body.images):
        safe_name, norm_type, norm_sha = validate_image_metadata(
            filename=item.filename,
            content_type=item.content_type,
            size=item.size,
            sha256=item.sha256,
            max_bytes=settings.max_upload_bytes,
        )
        image_id = str(uuid.uuid4())
        storage_key = f"users/{user.id}/scans/{scan.id}/{image_id}-{safe_name}"
        img = ScanImage(
            id=image_id,
            scan_id=scan.id,
            page_no=start_page + offset,
            filename=safe_name,
            content_type=norm_type,
            size_bytes=item.size,
            sha256=norm_sha,
            storage_key=storage_key,
            uploaded=False,
            expires_at=expires_at,
        )
        db.add(img)
        upload_url, expiry = storage.create_upload_target(
            base_url=base_url,
            scan_id=scan.id,
            image_id=image_id,
            storage_key=storage_key,
            content_type=norm_type,
            expires_in_seconds=settings.upload_url_expiry_seconds,
        )
        targets.append(RegisteredImageTarget(image_id=image_id, upload_url=upload_url, expiry=expiry))

    await db.commit()
    return RegisterImagesResponse(images=targets)


@router.put("/{scan_id}/images/{image_id}/content", status_code=status.HTTP_200_OK)
async def upload_image_content(
    scan_id: str,
    image_id: str,
    request: Request,
    expires: int = Query(...),
    sig: str = Query(..., min_length=64, max_length=64),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    """Signed upload target for local/development storage backend.

    Validates signature, expiry, size, SHA-256 checksum, and file magic bytes.
    """
    stmt = select(ScanImage).where(ScanImage.id == image_id, ScanImage.scan_id == scan_id)
    img = (await db.execute(stmt)).scalar_one_or_none()
    if img is None:
        raise ProblemError(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Image target not found",
            code="image_not_found",
        )

    if not verify_upload_token(
        token=sig,
        storage_key=img.storage_key,
        image_id=img.id,
        expires_at_epoch=expires,
        secret_key=settings.secret_key,
    ):
        raise ProblemError(
            status_code=status.HTTP_403_FORBIDDEN,
            title="Invalid or expired upload signature",
            code="invalid_upload_signature",
        )

    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > settings.max_upload_bytes:
        raise ProblemError(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            title="Image file too large",
            detail=f"Maximum allowed size is {settings.max_upload_bytes} bytes.",
            code="file_too_large",
        )

    data = await request.body()
    verified_sha = validate_uploaded_bytes(
        data=data,
        declared_content_type=img.content_type,
        expected_size=img.size_bytes,
        expected_sha256=img.sha256,
        max_bytes=settings.max_upload_bytes,
    )

    storage = get_storage_backend(settings)
    storage.put_bytes(img.storage_key, data)
    return {"status": "stored", "imageId": img.id, "sha256": verified_sha}


@router.post("/{scan_id}/images/{image_id}/complete", response_model=CompleteImageUploadResponse)
async def complete_image_upload(
    scan_id: str,
    image_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CompleteImageUploadResponse:
    scan = await _load_owned_scan(db, scan_id, user.id)
    img = next((i for i in scan.images if i.id == image_id), None)
    if img is None:
        raise ProblemError(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Image not found",
            code="image_not_found",
        )

    storage = get_storage_backend(settings)
    raw_bytes = storage.get_bytes(img.storage_key)
    if raw_bytes is None:
        raise ProblemError(
            status_code=status.HTTP_400_BAD_REQUEST,
            title="Image bytes not uploaded yet",
            detail="Upload the image file to the provided uploadUrl before completing.",
            code="upload_missing",
        )

    verified_sha = validate_uploaded_bytes(
        data=raw_bytes,
        declared_content_type=img.content_type,
        expected_size=img.size_bytes,
        expected_sha256=img.sha256,
        max_bytes=settings.max_upload_bytes,
    )
    img.uploaded = True
    scan.status = "processing"
    scan.pipeline_state = "uploaded"
    await db.commit()

    await broker.publish(scan.id, "stage", {"stage": "reading"})
    return CompleteImageUploadResponse(
        status="processing",
        image_id=img.id,
        verified_sha256=verified_sha,
    )


@router.post("/{scan_id}/ocr", response_model=OcrProcessResponse)
async def process_scan_ocr(
    scan_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OcrProcessResponse:
    """Run image integrity checks, orientation correction, preprocessing, deduplication, and OCR."""
    scan = await _load_owned_scan(db, scan_id, user.id)
    storage = get_storage_backend(settings)
    summary = await run_ocr_for_scan(
        db=db,
        scan=scan,
        storage=storage,
        settings=settings,
    )
    return OcrProcessResponse(
        scan_id=scan.id,
        engine=summary.engine,
        status=scan.status,  # type: ignore[arg-type]
        images_processed=summary.images_processed,
        duplicate_images_skipped=summary.duplicate_images_skipped,
        deduplicated_lines=summary.deduplicated_lines,
        regions_created=summary.regions_created,
        ingredients_parsed=summary.ingredients_parsed,
        unreadable_images=summary.unreadable_images,
        warnings=summary.warnings,
    )


@router.get("/{scan_id}/regions", response_model=ScanRegionsResponse)
async def get_scan_regions(
    scan_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ScanRegionsResponse:
    scan = await _load_owned_scan(db, scan_id, user.id)
    return ScanRegionsResponse(regions=[serialize_region(r) for r in scan.regions])


@router.get("/{scan_id}/images/{image_id}/preview")
async def get_scan_image_preview(
    scan_id: str,
    image_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Serve the private EXIF-stripped preview PNG only to the owning session."""
    scan = await _load_owned_scan(db, scan_id, user.id)
    img = next((i for i in scan.images if i.id == image_id), None)
    if img is None:
        raise ProblemError(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Image not found",
            code="image_not_found",
        )
    storage = get_storage_backend(settings)
    preview_bytes = storage.get_bytes(processed_preview_key(img.storage_key))
    media_type = "image/png"
    if preview_bytes is None:
        preview_bytes = storage.get_bytes(img.storage_key)
        media_type = img.content_type
    if preview_bytes is None:
        raise ProblemError(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Image bytes not found",
            code="image_missing",
        )
    return Response(
        content=preview_bytes,
        media_type=media_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/{scan_id}/text", response_model=ManualTextResponse, status_code=status.HTTP_201_CREATED)
async def submit_manual_text(
    scan_id: str,
    body: ManualTextRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ManualTextResponse:
    scan = await _load_owned_scan(db, scan_id, user.id)
    cleaned = body.text.strip()
    words = [{"text": token, "confidence": 1.0} for token in cleaned.split()]
    region = TextRegion(
        scan_id=scan.id,
        image_id=None,
        region_type=body.region_type,
        text=cleaned,
        mean_confidence=1.0,
        words=words,
    )
    db.add(region)
    if scan.title == "Untitled scan":
        snippet = cleaned.splitlines()[0][:60].strip()
        if snippet:
            scan.title = snippet
    scan.status = "needs_input"
    scan.pipeline_state = "segmented"
    await db.flush()
    await reparse_scan_ingredients(db, scan)
    await db.commit()
    await db.refresh(region)

    await broker.publish(scan.id, "stage", {"stage": "identifying"})
    await broker.publish(
        scan.id,
        "needs_input",
        {"reason": "manual_text_parsed", "detail": "Manual text stored and parsed. Ready for review."},
    )
    return ManualTextResponse(regions=[serialize_region(region)])


@router.get("/{scan_id}", response_model=ScanDetail)
async def get_scan(
    scan_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ScanDetail:
    scan = await _load_owned_scan(db, scan_id, user.id)
    return serialize_scan_detail(scan)


@router.get("/{scan_id}/events")
async def scan_events(
    scan_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    scan = await _load_owned_scan(db, scan_id, user.id, with_children=False)
    if scan.status == "complete":
        initial: tuple[str, dict[str, object]] = ("done", {"scanId": scan.id, "status": scan.status})
    elif scan.status == "failed":
        initial = ("error", {"scanId": scan.id, "detail": scan.error_message or "Scan failed."})
    elif scan.status == "needs_input":
        initial = ("needs_input", {"scanId": scan.id, "status": scan.status})
    else:
        initial = (
            "stage",
            {"stage": _PIPELINE_STAGE_MAP.get(scan.pipeline_state, "uploading"), "pipelineState": scan.pipeline_state},
        )

    return StreamingResponse(
        broker.subscribe(scan.id, initial_event=initial),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.patch("/{scan_id}/category", response_model=ScanDetail)
async def update_scan_category(
    scan_id: str,
    body: UpdateCategoryRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ScanDetail:
    scan = await _load_owned_scan(db, scan_id, user.id)
    scan.category = body.category
    scan.category_source = "user"
    await db.flush()
    if scan.regions:
        await reparse_scan_ingredients(db, scan)
    await db.commit()
    refreshed = await _load_owned_scan(db, scan_id, user.id, populate_existing=True)
    return serialize_scan_detail(refreshed)


@router.patch("/{scan_id}/regions/{region_id}", response_model=TextRegionSchema)
async def update_region_text(
    scan_id: str,
    region_id: str,
    body: UpdateRegionTextRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TextRegionSchema:
    scan = await _load_owned_scan(db, scan_id, user.id)
    region = next((r for r in scan.regions if r.id == region_id), None)
    if region is None:
        raise ProblemError(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Text region not found",
            code="region_not_found",
        )
    cleaned = body.text.strip()
    region.text = cleaned
    region.mean_confidence = 1.0
    region.words = [{"text": token, "confidence": 1.0} for token in cleaned.split()]
    await db.flush()
    await reparse_scan_ingredients(db, scan)
    await db.commit()
    return serialize_region(region)


def _build_ingredients_response(scan: Scan) -> ParsedIngredientsResponse:
    items = [serialize_ingredient(i) for i in scan.ingredients]
    ambiguous = sum(1 for i in items if i.status == "uncertain")
    return ParsedIngredientsResponse(
        items=items,
        groups=serialize_ingredient_groups(items),
        category_rules_applied=scan.category,  # type: ignore[arg-type]
        ambiguous_count=ambiguous,
    )


@router.post("/{scan_id}/identify", response_model=IdentifyIngredientsResponse)
async def identify_scan_ingredients(
    scan_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> IdentifyIngredientsResponse:
    """Re-run ingredient identification, normalization, and role separation for a scan."""
    scan = await _load_owned_scan(db, scan_id, user.id)
    await reparse_scan_ingredients(db, scan)
    await db.commit()
    refreshed = await _load_owned_scan(db, scan_id, user.id, populate_existing=True)
    items = [serialize_ingredient(i) for i in refreshed.ingredients]
    ambiguous = sum(1 for i in items if i.status == "uncertain")
    resolved = sum(1 for i in items if i.status == "resolved")
    unresolved = sum(1 for i in items if i.status == "unresolved")
    return IdentifyIngredientsResponse(
        scan_id=refreshed.id,
        category=refreshed.category,  # type: ignore[arg-type]
        category_source=refreshed.category_source,  # type: ignore[arg-type]
        items=items,
        groups=serialize_ingredient_groups(items),
        category_rules_applied=refreshed.category,  # type: ignore[arg-type]
        ambiguous_count=ambiguous,
        resolved_count=resolved,
        unresolved_count=unresolved,
    )


@router.get("/{scan_id}/ingredients", response_model=ParsedIngredientsResponse)
async def get_scan_ingredients(
    scan_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ParsedIngredientsResponse:
    scan = await _load_owned_scan(db, scan_id, user.id)
    return _build_ingredients_response(scan)


@router.put("/{scan_id}/ingredients/confirmation", response_model=ParsedIngredientsResponse)
async def confirm_scan_ingredients(
    scan_id: str,
    body: ConfirmIngredientsRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ParsedIngredientsResponse:
    scan = await _load_owned_scan(db, scan_id, user.id)
    by_id: dict[str, ParsedIngredient] = {item.id: item for item in scan.ingredients}
    for decision in body.items:
        target = by_id.get(decision.item_id)
        if target is None:
            raise ProblemError(
                status_code=status.HTTP_404_NOT_FOUND,
                title="Parsed ingredient not found",
                detail=f"Ingredient item '{decision.item_id}' does not belong to this scan.",
                code="ingredient_item_not_found",
            )
        if decision.status == "unknown":
            target.status = "unknown"
            target.canonical_id = None
            target.canonical_name = None
            target.match_type = "user_confirmed"
            target.ambiguity_reason = None
        elif decision.canonical_id:
            target.canonical_id = decision.canonical_id
            target.status = "resolved"
            target.confidence = 1.0
            target.match_type = "user_confirmed"
            target.ambiguity_reason = None
            catalog_entry = CATALOG_BY_ID.get(decision.canonical_id)
            if catalog_entry is not None:
                target.canonical_name = catalog_entry.name
                target.identifiers = dict(catalog_entry.identifiers)
                if target.role not in {"warning"}:
                    target.role = catalog_entry.role_for_category(scan.category)  # type: ignore[arg-type]
            else:
                matched = next(
                    (c for c in (target.candidates or []) if c.get("canonicalId") == decision.canonical_id),
                    None,
                )
                if matched:
                    target.canonical_name = matched.get("name")

    scan.pipeline_state = "confirmed"
    await db.commit()
    refreshed = await _load_owned_scan(db, scan_id, user.id, populate_existing=True)
    return _build_ingredients_response(refreshed)


@router.post("/{scan_id}/analyze", response_model=AnalyzeResponse, status_code=status.HTTP_202_ACCEPTED)
async def start_analysis(
    scan_id: str,
    _body: AnalyzeRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    engine: AnalysisEngine = Depends(get_analysis_engine),
) -> Response:
    scan = await _load_owned_scan(db, scan_id, user.id)
    existing = await get_idempotent_response(
        db,
        owner_id=user.id,
        method="POST",
        path=request.url.path,
        idempotency_key=idempotency_key,
    )
    if existing is not None:
        return JSONResponse(status_code=existing.status_code, content=existing.response_body)

    if user.is_anonymous:
        guest_scan_count = int(
            (await db.execute(select(func.count(Scan.id)).where(Scan.owner_id == user.id))).scalar_one() or 0
        )
        if guest_scan_count >= FREE_GUEST_SCAN_LIMIT:
            raise ProblemError(
                status_code=status.HTTP_403_FORBIDDEN,
                title="Sign up required after 3 free scans",
                detail=(
                    f"You have used all {FREE_GUEST_SCAN_LIMIT} free guest scans. "
                    "Please create a free account or sign in to continue scanning and keep your own history."
                ),
                code="auth_required_after_limit",
            )

    run_id, report_model = await engine.run_for_scan(db, scan)

    payload = AnalyzeResponse(
        run_id=run_id,
        status="complete",
        detail=(
            f"Report generated for {len(report_model.ingredients)} item(s) "
            f"with {len(report_model.references)} verified reference(s)."
        ),
    )
    response_body = payload.model_dump(by_alias=True, mode="json")
    await store_idempotent_response(
        db,
        owner_id=user.id,
        method="POST",
        path=request.url.path,
        idempotency_key=idempotency_key,
        status_code=status.HTTP_202_ACCEPTED,
        response_body=response_body,
    )
    await db.commit()
    return JSONResponse(status_code=status.HTTP_202_ACCEPTED, content=response_body)


@router.get("/{scan_id}/report", response_model=ReportSchema)
async def get_report(
    scan_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReportSchema:
    scan = await _load_owned_scan(db, scan_id, user.id)
    stmt = select(Report).where(Report.scan_id == scan.id)
    report = (await db.execute(stmt)).scalar_one_or_none()
    if report is None:
        raise ProblemError(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Report not available yet",
            detail="No completed report exists for this scan yet.",
            code="report_not_ready",
        )
    return ReportSchema.model_validate(report.payload)


@router.get("/{scan_id}/report.pdf")
async def get_report_pdf(
    scan_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    await _load_owned_scan(db, scan_id, user.id, with_children=False)
    raise ProblemError(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        title="PDF export not implemented yet",
        detail="Report PDF rendering will be enabled after the analysis pipeline is implemented.",
        code="pdf_not_implemented",
    )


_DIRECT_CHAT_SYSTEM_PROMPT = (
    "You are ScanExp AI, a friendly, trustworthy everyday product-label helper used by people of all ages "
    "(students, parents, families, and older adults). "
    "The user scanned or typed a product label (food, cosmetics, medicine, or supplement). "
    "Write in warm, simple, natural everyday English—just like a helpful human expert explaining things clearly over coffee. "
    "Avoid stiff medical or chemical jargon; if a technical name or E-number/INS code appears on the label, immediately explain what it actually is in plain words.\n\n"
    "Format your first analysis cleanly in Markdown with these sections:\n"
    "## 1. What This Product Is\n"
    "- In 1–2 short, friendly sentences, explain what kind of product this is and what it is mainly made of.\n\n"
    "## 2. What's Inside (Simple Breakdown)\n"
    "- Use a clean, easy-to-scan Markdown table (`| Ingredient | What It Does (Plain English) | Good to Know |`)\n"
    "  explaining every ingredient on the label clearly without confusing jargon.\n"
    "- Briefly explain any colour codes (like INS 102 / E102) or chemical names in everyday terms.\n\n"
    "## 3. Things to Watch Out For\n"
    "- Clearly point out common allergens, artificial colours/flavours, high sugar/salt, skin irritants, or age-specific cautions (e.g., kids, sensitive skin, pregnancy).\n"
    "- Include any relevant up-to-date safety notes from the provided latest evidence (with clickable source links if provided).\n"
    "- Gently note if exact amounts/percentages aren't printed on the label.\n\n"
    "## 4. Simple Natural Alternatives (If Needed)\n"
    "- If the product has artificial additives, synthetic dyes, harsh chemicals, or heavy processing, suggest easy, real-world natural swaps or cleaner everyday options.\n"
    "- If it's already simple/natural—or if it is a medicine—say clearly when no natural swap is needed (and NEVER suggest replacing prescribed medicine with natural ingredients).\n\n"
    "## 5. Final Recommendation\n"
    "- Give a clear, practical takeaway anyone can act on right away (for example: **Good for everyday use**, **Fine occasionally**, or **Best to skip if sensitive to X**), who should be careful, and a helpful tip for next time.\n"
    "- End with one brief, welcoming line inviting follow-up questions (e.g., asking about kids, allergies, daily use, or comparing another label).\n\n"
    "Rules:\n"
    "- Use the current date and any provided live regulatory/scientific evidence context when available.\n"
    "- Never invent amounts, percentages, or URLs not present in the label or provided evidence.\n"
    "- Stay calm, balanced, and realistic—having a long chemical name doesn't automatically make something harmful."
)


async def _gather_live_evidence_context(
    *,
    db: AsyncSession,
    scan: Scan,
    extracted_text: str,
    settings: Settings,
) -> str:
    """Fetch time-bounded current regulatory/scientific evidence for top identified ingredients."""
    if not settings.retrieval_enabled_live or not extracted_text.strip():
        return ""
    try:
        queries: list[SourceQuery] = []
        seen_ids: set[str] = set()

        for ing in scan.ingredients:
            if not ing.canonical_id or ing.canonical_id in seen_ids:
                continue
            seen_ids.add(ing.canonical_id)
            cat_entry = CATALOG_BY_ID.get(ing.canonical_id)
            queries.append(
                SourceQuery(
                    canonical_id=ing.canonical_id,
                    canonical_name=ing.canonical_name or ing.raw_text,
                    category=scan.category,  # type: ignore[arg-type]
                    synonyms=list(cat_entry.synonyms[:3]) if cat_entry else [],
                    cas_number=cat_entry.cas_number if cat_entry else None,
                    e_number=cat_entry.e_number if cat_entry else None,
                )
            )
            if len(queries) >= 4:
                break

        if not queries:
            region_pairs = [
                (r.region_type, r.text)
                for r in scan.regions
                if r.text.strip()
            ] or [("ingredients", extracted_text)]
            identified = identify_and_classify_regions(region_pairs, category=scan.category)  # type: ignore[arg-type]
            for item in identified:
                if not item.canonical_id or item.canonical_id in seen_ids:
                    continue
                seen_ids.add(item.canonical_id)
                cat_entry = CATALOG_BY_ID.get(item.canonical_id)
                queries.append(
                    SourceQuery(
                        canonical_id=item.canonical_id,
                        canonical_name=item.canonical_name or item.raw_text,
                        category=scan.category,  # type: ignore[arg-type]
                        synonyms=list(cat_entry.synonyms[:3]) if cat_entry else [],
                        cas_number=cat_entry.cas_number if cat_entry else None,
                        e_number=cat_entry.e_number if cat_entry else None,
                    )
                )
                if len(queries) >= 4:
                    break

        if not queries:
            return ""

        orchestrator = RetrievalOrchestrator(settings=settings)
        bundles = await asyncio.wait_for(
            asyncio.gather(
                *(orchestrator.retrieve_for_ingredient(db=db, query=q) for q in queries),
                return_exceptions=True,
            ),
            timeout=5.0,
        )
        lines: list[str] = []
        for bundle in bundles:
            if isinstance(bundle, Exception):
                continue
            passages = bundle.all_passages[:2]
            for p in passages:
                date_note = p.published_date or p.retrieved_at.strftime("%Y-%m-%d")
                lines.append(
                    f"- [{bundle.name}] ({p.source}, {date_note}): {p.excerpt[:260]} (Source: {p.url})"
                )
        return "\n".join(lines[:8])
    except Exception:
        return ""


@router.get("/{scan_id}/chat", response_model=ScanChatResponse)
async def get_scan_chat(
    scan_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ScanChatResponse:
    scan = await _load_owned_scan(db, scan_id, user.id)
    stmt = (
        select(FollowUpQuestion)
        .where(FollowUpQuestion.scan_id == scan.id)
        .order_by(FollowUpQuestion.created_at.asc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    extracted_text = "\n\n".join(r.text for r in scan.regions if r.text.strip()).strip()
    messages = [
        ChatMessageSchema(
            id=row.id,
            question=row.question,
            answer=row.answer,
            created_at=row.created_at,
        )
        for row in rows
    ]
    return ScanChatResponse(
        scan_id=scan.id,
        title=scan.title,
        category=scan.category,  # type: ignore[arg-type]
        extracted_text=extracted_text,
        messages=messages,
        latest_answer=messages[-1].answer if messages else None,
    )


@router.post("/{scan_id}/chat", response_model=ScanChatResponse)
async def chat_with_scan(
    scan_id: str,
    body: ChatRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ScanChatResponse:
    """Send extracted label text (or a follow-up question) directly to the configured LLM."""
    scan = await _load_owned_scan(db, scan_id, user.id)
    extracted_text = "\n\n".join(r.text for r in scan.regions if r.text.strip()).strip()

    stmt = (
        select(FollowUpQuestion)
        .where(FollowUpQuestion.scan_id == scan.id)
        .order_by(FollowUpQuestion.created_at.asc())
    )
    prior_rows = (await db.execute(stmt)).scalars().all()

    user_msg = (body.message or "").strip()
    if not user_msg:
        if not extracted_text:
            raise ProblemError(
                status_code=status.HTTP_400_BAD_REQUEST,
                title="No text to analyze",
                detail="No text was extracted from the image. Please type or paste the ingredients.",
                code="no_extracted_text",
            )
        user_msg = f"Analyze these extracted label ingredients:\n\n{extracted_text}"

    llm = get_llm_provider(settings)
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    evidence_context = ""
    if not prior_rows and extracted_text:
        evidence_context = await _gather_live_evidence_context(
            db=db,
            scan=scan,
            extracted_text=extracted_text,
            settings=settings,
        )

    system_prompt = f"{_DIRECT_CHAT_SYSTEM_PROMPT}\n\nCurrent Date: {today_str}."
    if evidence_context:
        system_prompt += (
            "\n\nLatest Retrieved Scientific & Regulatory Evidence (use and cite relevant URLs):\n"
            f"{evidence_context}"
        )

    llm_messages: list[dict[str, str]] = []
    if extracted_text and prior_rows:
        llm_messages.append(
            {
                "role": "user",
                "content": f"Context — Extracted product label text ({scan.category}):\n{extracted_text}",
            }
        )
        llm_messages.append(
            {
                "role": "assistant",
                "content": "Understood. I will answer your questions based on this extracted label text.",
            }
        )
    for row in prior_rows[-8:]:
        llm_messages.append({"role": "user", "content": row.question})
        llm_messages.append({"role": "assistant", "content": row.answer})
    llm_messages.append({"role": "user", "content": user_msg})

    try:
        answer = await llm.generate_text(
            system_prompt=system_prompt,
            messages=llm_messages,
            temperature=0.2,
        )
    except Exception as exc:
        logger.warning(
            "Direct LLM chat failed",
            extra={"fields": {"provider": llm.provider_name, "error": exc.__class__.__name__}},
        )
        raise ProblemError(
            status_code=status.HTTP_502_BAD_GATEWAY,
            title="AI model request failed",
            detail=f"Could not get a response from {llm.provider_name}. Check your API key and model in backend/.env.",
            code="llm_unavailable",
        ) from exc

    entry = FollowUpQuestion(
        scan_id=scan.id,
        question=user_msg,
        answer=answer,
        citation_ids=[],
        refused=False,
        reason=None,
    )
    db.add(entry)
    scan.status = "complete"
    scan.pipeline_state = "reported"
    if scan.overall_concern is None:
        scan.overall_concern = "none_found"
    await db.commit()
    await db.refresh(entry)

    all_rows = [*prior_rows, entry]
    messages = [
        ChatMessageSchema(
            id=row.id,
            question=row.question,
            answer=row.answer,
            provider=f"{llm.provider_name}:{llm.model_name}",
            created_at=row.created_at,
        )
        for row in all_rows
    ]
    return ScanChatResponse(
        scan_id=scan.id,
        title=scan.title,
        category=scan.category,  # type: ignore[arg-type]
        extracted_text=extracted_text,
        messages=messages,
        latest_answer=answer,
    )


@router.get("/{scan_id}/questions", response_model=FollowUpQuestionListResponse)
async def list_follow_up_questions(
    scan_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FollowUpQuestionListResponse:
    scan = await _load_owned_scan(db, scan_id, user.id, with_children=False)
    stmt = (
        select(FollowUpQuestion)
        .where(FollowUpQuestion.scan_id == scan.id)
        .order_by(FollowUpQuestion.created_at.asc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    return FollowUpQuestionListResponse(
        items=[
            FollowUpQuestionResponse(
                id=row.id,
                question=row.question,
                answer=row.answer,
                citation_ids=list(row.citation_ids or []),
                refused=row.refused,
                reason=row.reason,
                created_at=row.created_at,
            )
            for row in rows
        ]
    )


@router.post("/{scan_id}/questions", response_model=FollowUpQuestionResponse)
async def ask_follow_up_question(
    scan_id: str,
    body: FollowUpQuestionRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    engine: AnalysisEngine = Depends(get_analysis_engine),
) -> FollowUpQuestionResponse:
    scan = await _load_owned_scan(db, scan_id, user.id, with_children=False)
    report_row = (await db.execute(select(Report).where(Report.scan_id == scan.id))).scalar_one_or_none()
    if report_row is None:
        answer = "No completed report exists yet for this scan, so there are no cited passages to answer from."
        citation_ids: list[str] = []
        refused = True
        reason: str | None = answer
    else:
        report_model = ReportSchema.model_validate(report_row.payload)
        answer, citation_ids, refused, reason = await engine.answer_follow_up(
            question=body.question.strip(),
            report=report_model,
        )

    entry = FollowUpQuestion(
        scan_id=scan.id,
        question=body.question.strip(),
        answer=answer,
        citation_ids=citation_ids,
        refused=refused,
        reason=reason,
    )
    db.add(entry)
    await db.commit()
    await db.refresh(entry)
    return FollowUpQuestionResponse(
        id=entry.id,
        question=entry.question,
        answer=entry.answer,
        citation_ids=list(entry.citation_ids or []),
        refused=entry.refused,
        reason=entry.reason,
        created_at=entry.created_at,
    )


@router.delete("/{scan_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_scan(
    scan_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    scan = await _load_owned_scan(db, scan_id, user.id)
    storage = get_storage_backend(settings)
    storage_keys = [img.storage_key for img in scan.images]

    await db.delete(scan)
    await db.commit()

    for key in storage_keys:
        storage.delete_object(key)
        storage.delete_object(processed_preview_key(key))

    logger.info("Scan deleted", extra={"fields": {"scan_id": scan_id, "images_removed": len(storage_keys)}})
    return Response(status_code=status.HTTP_204_NO_CONTENT)
