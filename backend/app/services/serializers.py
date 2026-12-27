from app.db.models.scan import ParsedIngredient, Scan, ScanImage, TextRegion
from app.schemas.scan import (
    IngredientCandidate,
    IngredientGroupsSchema,
    OcrWord,
    ParsedIngredientSchema,
    ScanDetail,
    ScanImageSchema,
    ScanSummary,
    TextRegionSchema,
)
from app.services.retention import is_expired


def serialize_region(region: TextRegion) -> TextRegionSchema:
    return TextRegionSchema(
        id=region.id,
        image_id=region.image_id,
        region_type=region.region_type,  # type: ignore[arg-type]
        text=region.text,
        mean_confidence=region.mean_confidence,
        words=[OcrWord(**word) for word in (region.words or [])],
    )


def serialize_ingredient(item: ParsedIngredient) -> ParsedIngredientSchema:
    return ParsedIngredientSchema(
        item_id=item.id,
        position=item.position,
        raw_text=item.raw_text,
        canonical_id=item.canonical_id,
        canonical_name=item.canonical_name,
        confidence=item.confidence,
        status=item.status,  # type: ignore[arg-type]
        role=(item.role or "other"),  # type: ignore[arg-type]
        match_type=(item.match_type or "none"),  # type: ignore[arg-type]
        matched_term=item.matched_term,
        stated_amount=item.stated_amount,
        identifiers=dict(item.identifiers or {}),
        ambiguity_reason=item.ambiguity_reason,
        source_region_id=item.source_region_id,
        candidates=[IngredientCandidate(**c) for c in (item.candidates or [])],
    )


def serialize_ingredient_groups(items: list[ParsedIngredientSchema]) -> IngredientGroupsSchema:
    groups = IngredientGroupsSchema()
    for item in items:
        if item.role == "active":
            groups.active.append(item)
        elif item.role == "inactive":
            groups.inactive.append(item)
        elif item.role == "nutrient":
            groups.nutrients.append(item)
        elif item.role == "food_additive":
            groups.food_additives.append(item)
        elif item.role == "warning":
            groups.warnings.append(item)
        else:
            groups.other.append(item)
    return groups


def serialize_image(image: ScanImage) -> ScanImageSchema:
    return ScanImageSchema(
        id=image.id,
        page_no=image.page_no,
        width=image.width,
        height=image.height,
        quality_flags=list(image.quality_flags or []),
    )


def serialize_scan_summary(scan: Scan) -> ScanSummary:
    unresolved = sum(1 for ing in scan.ingredients if ing.status in {"uncertain", "unresolved"})
    return ScanSummary(
        id=scan.id,
        title=scan.title,
        category=scan.category,  # type: ignore[arg-type]
        created_at=scan.created_at,
        status=scan.status,  # type: ignore[arg-type]
        image_count=sum(1 for img in scan.images if not is_expired(img)),
        ingredient_count=len(scan.ingredients),
        unresolved_count=unresolved,
        overall_concern=scan.overall_concern,  # type: ignore[arg-type]
    )


def serialize_scan_detail(scan: Scan) -> ScanDetail:
    summary = serialize_scan_summary(scan)
    return ScanDetail(
        **summary.model_dump(),
        pipeline_state=scan.pipeline_state,  # type: ignore[arg-type]
        category_source=scan.category_source,  # type: ignore[arg-type]
        images=[serialize_image(img) for img in scan.images if not is_expired(img)],
        regions=[serialize_region(reg) for reg in scan.regions],
        ingredients=[serialize_ingredient(ing) for ing in scan.ingredients],
    )
