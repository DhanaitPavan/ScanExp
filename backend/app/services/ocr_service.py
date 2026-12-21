from dataclasses import dataclass, field

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.llm_provider import get_llm_provider
from app.core.config import Settings
from app.core.logging import get_logger
from app.db.models.scan import ParsedIngredient, Scan, TextRegion
from app.pipeline.image_processing import (
    ImageProcessingError,
    hamming_distance,
    prepare_image_for_ocr,
)
from app.pipeline.ingredient_identifier import (
    detect_category_from_regions,
    identify_and_classify_regions,
)
from app.pipeline.ocr_engine import OcrLineResult, OcrWordResult, get_ocr_engine
from app.pipeline.segmentation import (
    SegmentedRegion,
    clean_ocr_label_text,
    segment_lines_with_dedup,
)
from app.pipeline.vision_ocr import extract_with_vision_llm, repair_ocr_text_with_llm
from app.services.sse import broker
from app.services.storage import StorageBackend

logger = get_logger("scanexp.ocr_service")

NEAR_DUPLICATE_DHASH_THRESHOLD = 4


def processed_preview_key(storage_key: str) -> str:
    return f"{storage_key}.preview.png"


@dataclass
class OcrRunSummary:
    engine: str
    images_processed: int
    duplicate_images_skipped: int
    deduplicated_lines: int
    regions_created: int
    ingredients_parsed: int
    unreadable_images: int
    warnings: list[str] = field(default_factory=list)


async def run_ocr_for_scan(
    *,
    db: AsyncSession,
    scan: Scan,
    storage: StorageBackend,
    settings: Settings,
) -> OcrRunSummary:
    """Validate, preprocess, deduplicate, OCR, segment, and persist extracted content.

    Strictly avoids inventing missing text: unreadable or empty images produce zero
    invented words and are flagged clearly for user review.
    """
    uploaded_images = [img for img in scan.images if img.uploaded]
    if not uploaded_images:
        return OcrRunSummary(
            engine="none",
            images_processed=0,
            duplicate_images_skipped=0,
            deduplicated_lines=0,
            regions_created=0,
            ingredients_parsed=0,
            unreadable_images=0,
            warnings=["No uploaded images are available for OCR."],
        )

    await broker.publish(scan.id, "stage", {"stage": "reading"})

    engine = get_ocr_engine(settings.ocr_provider)
    engine_name = engine.name if engine is not None else "unavailable"
    warnings: list[str] = []
    if engine is None:
        warnings.append(
            f"OCR engine '{settings.ocr_provider}' is not available on this server. "
            "Images were validated and preprocessed; enter label text manually or configure Tesseract/Windows OCR."
        )

    seen_sha: set[str] = set()
    seen_dhashes: list[str] = []
    image_lines: list[tuple[str | None, list[OcrLineResult]]] = []
    duplicate_images = 0
    unreadable_images = 0
    processed_count = 0

    for img in uploaded_images:
        raw_bytes = storage.get_bytes(img.storage_key)
        if raw_bytes is None:
            img.quality_flags = ["missing_file"]
            unreadable_images += 1
            warnings.append(f"Image {img.page_no} could not be read from storage.")
            continue

        # Exact duplicate file detection across multi-image upload
        if img.sha256 in seen_sha:
            img.quality_flags = ["duplicate_image"]
            duplicate_images += 1
            warnings.append(f"Image {img.page_no} skipped (exact duplicate of an earlier photo).")
            continue
        seen_sha.add(img.sha256)

        try:
            prepared = prepare_image_for_ocr(raw_bytes)
        except ImageProcessingError as exc:
            img.quality_flags = ["unreadable", exc.code]
            unreadable_images += 1
            warnings.append(f"Image {img.page_no}: {exc.message}")
            continue

        # Store EXIF-stripped clean preview privately
        storage.put_bytes(processed_preview_key(img.storage_key), prepared.preview_png)

        # Update measured image dimensions & quality flags
        img.width = prepared.quality.width
        img.height = prepared.quality.height
        flags = list(prepared.quality.flags)

        # Visual near-duplicate check across multiple images
        if any(hamming_distance(prepared.dhash, prev) <= NEAR_DUPLICATE_DHASH_THRESHOLD for prev in seen_dhashes):
            flags.append("duplicate_image")
            img.quality_flags = flags
            duplicate_images += 1
            warnings.append(f"Image {img.page_no} appears visually identical to an earlier photo and was skipped.")
            continue
        seen_dhashes.append(prepared.dhash)

        processed_count += 1

        # 1. Try Vision LLM OCR first when an LLM API key is configured (dramatically better on curved/noisy labels)
        ocr_result = await extract_with_vision_llm(
            prepared.vision_jpeg,
            settings=settings,
            mime_type="image/jpeg",
        )
        if ocr_result is not None:
            engine_name = ocr_result.engine

        # 2. Fall back to local OCR engine (Windows OCR / Tesseract)
        if ocr_result is None:
            if engine is None:
                img.quality_flags = flags
                continue

            ocr_result = await engine.extract(prepared.ocr_enhanced_png, quality_flags=flags)
            if prepared.ocr_threshold_png is not None and len(ocr_result.words) < 3:
                fallback_result = await engine.extract(prepared.ocr_threshold_png, quality_flags=flags)
                if len(fallback_result.words) > len(ocr_result.words):
                    ocr_result = fallback_result

            # 3. Clean noisy local OCR output (LLM repair if configured, plus deterministic cleanup)
            if ocr_result.raw_text.strip():
                llm = get_llm_provider(settings)
                repaired = await repair_ocr_text_with_llm(ocr_result.raw_text, llm=llm)
                if repaired is not None:
                    ocr_result = repaired
                else:
                    cleaned_lines: list[OcrLineResult] = []
                    for line in ocr_result.lines:
                        cleaned_str = clean_ocr_label_text(line.text)
                        if cleaned_str:
                            cleaned_words = [
                                OcrWordResult(
                                    text=tok,
                                    confidence=round(max(0.75, ocr_result.mean_confidence), 2),
                                )
                                for tok in cleaned_str.split()
                            ]
                            cleaned_lines.append(OcrLineResult(text=cleaned_str, words=cleaned_words))
                    if cleaned_lines:
                        ocr_result.lines = cleaned_lines
                        ocr_result.words = [w for ln in cleaned_lines for w in ln.words]
                        ocr_result.raw_text = "\n".join(ln.text for ln in cleaned_lines)

        if not ocr_result.words:
            flags.append("unreadable_text")
            unreadable_images += 1
            warnings.append(
                f"No readable text could be extracted from image {img.page_no}. "
                "Try a sharper, well-lit photo or enter the text manually."
            )
        elif ocr_result.mean_confidence < 0.72:
            flags.append("low_ocr_confidence")

        for w_msg in ocr_result.warnings:
            if w_msg not in warnings:
                warnings.append(w_msg)

        img.quality_flags = flags
        if ocr_result.lines:
            image_lines.append((img.id, ocr_result.lines))

    await broker.publish(scan.id, "stage", {"stage": "identifying"})

    # Cross-image line deduplication & semantic region segmentation
    regions, dedup_lines = segment_lines_with_dedup(image_lines)

    # Replace previously OCR-generated regions (preserve manual text regions with image_id=None if OCR returned nothing)
    await db.execute(delete(TextRegion).where(TextRegion.scan_id == scan.id, TextRegion.image_id.is_not(None)))
    await db.execute(delete(ParsedIngredient).where(ParsedIngredient.scan_id == scan.id))

    persisted_regions: list[tuple[str | None, SegmentedRegion]] = []
    for seg in regions:
        row = TextRegion(
            scan_id=scan.id,
            image_id=seg.image_id,
            region_type=seg.region_type,
            text=seg.text,
            mean_confidence=seg.mean_confidence,
            words=[
                {
                    "text": w.text,
                    "confidence": w.confidence,
                    **({"suggestion": w.suggestion} if w.suggestion else {}),
                }
                for w in seg.words
            ],
        )
        db.add(row)
        await db.flush()
        persisted_regions.append((row.id, seg))

    if scan.category_source == "auto" and regions:
        detected = detect_category_from_regions(regions)
        if detected is not None:
            scan.category = detected

    identified_items = identify_and_classify_regions(
        persisted_regions,
        category=scan.category,  # type: ignore[arg-type]
    )
    for item in identified_items:
        db.add(
            ParsedIngredient(
                scan_id=scan.id,
                source_region_id=item.source_region_id,
                position=item.position,
                raw_text=item.raw_text,
                canonical_id=item.canonical_id,
                canonical_name=item.canonical_name,
                confidence=item.confidence,
                status=item.status,
                role=item.role,
                match_type=item.match_type,
                matched_term=item.matched_term,
                stated_amount=item.stated_amount,
                identifiers=item.identifiers,
                ambiguity_reason=item.ambiguity_reason,
                candidates=[
                    {"canonicalId": c.canonical_id, "name": c.name, "score": c.score}
                    for c in item.candidates
                ],
            )
        )

    ingredient_count = sum(1 for item in identified_items if item.role not in {"warning", "other"})
    if scan.title == "Untitled scan" and ingredient_count:
        first_ing = next(item for item in identified_items if item.role not in {"warning", "other"})
        label_name = first_ing.canonical_name or first_ing.raw_text
        scan.title = (
            f"{label_name[:45]} product"
            if ingredient_count == 1
            else f"Scan ({ingredient_count} ingredients)"
        )
    elif scan.title == "Untitled scan" and regions:
        snippet = regions[0].text.splitlines()[0][:60].strip()
        if snippet:
            scan.title = snippet

    scan.status = "needs_input"
    scan.pipeline_state = "normalized" if identified_items else ("segmented" if regions else "ocr_done")
    await db.commit()

    await broker.publish(
        scan.id,
        "needs_input",
        {
            "scanId": scan.id,
            "regions": len(regions),
            "ingredients": len(identified_items),
            "warnings": warnings,
        },
    )

    logger.info(
        "OCR pipeline complete",
        extra={
            "fields": {
                "scan_id": scan.id,
                "engine": engine_name,
                "images": processed_count,
                "duplicates": duplicate_images,
                "dedup_lines": dedup_lines,
                "regions": len(regions),
                "ingredients": len(identified_items),
            }
        },
    )

    return OcrRunSummary(
        engine=engine_name,
        images_processed=processed_count,
        duplicate_images_skipped=duplicate_images,
        deduplicated_lines=dedup_lines,
        regions_created=len(regions),
        ingredients_parsed=len(identified_items),
        unreadable_images=unreadable_images,
        warnings=warnings,
    )


async def reparse_scan_ingredients(db: AsyncSession, scan: Scan) -> list[ParsedIngredient]:
    """Re-parse, identify, normalize, and role-separate ingredients from current TextRegion rows."""
    await db.refresh(scan, attribute_names=["regions"])
    region_pairs: list[tuple[str | None, SegmentedRegion]] = [
        (
            r.id,
            SegmentedRegion(
                image_id=r.image_id,
                region_type=r.region_type,  # type: ignore[arg-type]
                text=r.text,
                mean_confidence=r.mean_confidence,
                words=[_word_from_dict(w) for w in (r.words or [])],
            ),
        )
        for r in scan.regions
    ]
    segments_only = [seg for _, seg in region_pairs]

    if scan.category_source == "auto" and segments_only:
        detected = detect_category_from_regions(segments_only)
        if detected is not None:
            scan.category = detected

    identified_items = identify_and_classify_regions(
        region_pairs,
        category=scan.category,  # type: ignore[arg-type]
    )

    await db.execute(delete(ParsedIngredient).where(ParsedIngredient.scan_id == scan.id))
    created: list[ParsedIngredient] = []
    for item in identified_items:
        row = ParsedIngredient(
            scan_id=scan.id,
            source_region_id=item.source_region_id,
            position=item.position,
            raw_text=item.raw_text,
            canonical_id=item.canonical_id,
            canonical_name=item.canonical_name,
            confidence=item.confidence,
            status=item.status,
            role=item.role,
            match_type=item.match_type,
            matched_term=item.matched_term,
            stated_amount=item.stated_amount,
            identifiers=item.identifiers,
            ambiguity_reason=item.ambiguity_reason,
            candidates=[
                {"canonicalId": c.canonical_id, "name": c.name, "score": c.score}
                for c in item.candidates
            ],
        )
        db.add(row)
        created.append(row)

    scan.pipeline_state = "normalized" if created else scan.pipeline_state
    await db.flush()
    return created


def _word_from_dict(raw: dict):
    from app.pipeline.ocr_engine import OcrWordResult

    return OcrWordResult(
        text=str(raw.get("text", "")),
        confidence=float(raw.get("confidence", 0.0)),
        suggestion=raw.get("suggestion"),
    )
