from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from app.schemas.common import (
    CamelModel,
    Category,
    ConcernLevel,
    IngredientMatchType,
    IngredientRole,
    PipelineState,
    RegionType,
    ResolutionStatus,
    ScanStatus,
    StreamStage,
)


class UploadLimits(CamelModel):
    max_images: int
    max_bytes: int


class CreateScanRequest(CamelModel):
    category: Category | None = None
    locale: str = Field(default="en", min_length=2, max_length=16)
    title: str | None = Field(default=None, max_length=200)


class CreateScanResponse(CamelModel):
    scan_id: str
    status: Literal["created"] = "created"
    upload_limits: UploadLimits


class RegisterImageItem(CamelModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=3, max_length=100)
    size: int = Field(gt=0)
    sha256: str = Field(min_length=64, max_length=64)


class RegisterImagesRequest(CamelModel):
    images: list[RegisterImageItem] = Field(min_length=1, max_length=20)


class RegisteredImageTarget(CamelModel):
    image_id: str
    upload_url: str
    expiry: datetime


class RegisterImagesResponse(CamelModel):
    images: list[RegisteredImageTarget]


class CompleteImageUploadResponse(CamelModel):
    status: Literal["processing", "needs_input"] = "needs_input"
    image_id: str
    verified_sha256: str


class ManualTextRequest(CamelModel):
    text: str = Field(min_length=3, max_length=25000)
    region_type: RegionType = "ingredients"


class OcrWord(CamelModel):
    text: str
    confidence: float = Field(ge=0.0, le=1.0)
    suggestion: str | None = None


class TextRegionSchema(CamelModel):
    id: str
    image_id: str | None = None
    region_type: RegionType
    text: str
    mean_confidence: float
    words: list[OcrWord]


class ManualTextResponse(CamelModel):
    regions: list[TextRegionSchema]


class ScanRegionsResponse(CamelModel):
    regions: list[TextRegionSchema]


class OcrProcessResponse(CamelModel):
    scan_id: str
    engine: str
    status: ScanStatus
    images_processed: int
    duplicate_images_skipped: int
    deduplicated_lines: int
    regions_created: int
    ingredients_parsed: int
    unreadable_images: int
    warnings: list[str] = Field(default_factory=list)


class UpdateRegionTextRequest(CamelModel):
    text: str = Field(min_length=1, max_length=25000)


class UpdateCategoryRequest(CamelModel):
    category: Category


class IngredientCandidate(CamelModel):
    canonical_id: str
    name: str
    score: float


class ParsedIngredientSchema(CamelModel):
    item_id: str
    position: int
    raw_text: str
    canonical_id: str | None = None
    canonical_name: str | None = None
    confidence: float
    status: ResolutionStatus
    role: IngredientRole = "other"
    match_type: IngredientMatchType = "none"
    matched_term: str | None = None
    stated_amount: str | None = None
    identifiers: dict[str, str] = Field(default_factory=dict)
    ambiguity_reason: str | None = None
    source_region_id: str | None = None
    candidates: list[IngredientCandidate]


class IngredientGroupsSchema(CamelModel):
    active: list[ParsedIngredientSchema] = Field(default_factory=list)
    inactive: list[ParsedIngredientSchema] = Field(default_factory=list)
    nutrients: list[ParsedIngredientSchema] = Field(default_factory=list)
    food_additives: list[ParsedIngredientSchema] = Field(default_factory=list)
    warnings: list[ParsedIngredientSchema] = Field(default_factory=list)
    other: list[ParsedIngredientSchema] = Field(default_factory=list)


class ParsedIngredientsResponse(CamelModel):
    items: list[ParsedIngredientSchema]
    groups: IngredientGroupsSchema = Field(default_factory=IngredientGroupsSchema)
    category_rules_applied: Category | None = None
    ambiguous_count: int = 0


class IdentifyIngredientsResponse(ParsedIngredientsResponse):
    scan_id: str
    category: Category
    category_source: Literal["auto", "user"]
    resolved_count: int
    unresolved_count: int


class IngredientConfirmationItem(CamelModel):
    item_id: str
    canonical_id: str | None = None
    status: Literal["resolved", "unknown"] | None = None


class ConfirmIngredientsRequest(CamelModel):
    items: list[IngredientConfirmationItem] = Field(default_factory=list)


class AnalyzeRequest(CamelModel):
    depth: Literal["summary", "full"] = "full"


class AnalyzeResponse(CamelModel):
    run_id: str
    status: Literal["queued", "processing", "complete", "failed", "not_implemented"] = "queued"
    detail: str | None = None


class ScanImageSchema(CamelModel):
    id: str
    page_no: int
    width: int
    height: int
    quality_flags: list[str]


class ScanSummary(CamelModel):
    id: str
    title: str
    category: Category
    created_at: datetime
    status: ScanStatus
    image_count: int
    ingredient_count: int
    unresolved_count: int
    overall_concern: ConcernLevel | None = None


class ScanDetail(ScanSummary):
    pipeline_state: PipelineState
    category_source: Literal["auto", "user"]
    images: list[ScanImageSchema]
    regions: list[TextRegionSchema]
    ingredients: list[ParsedIngredientSchema]


class ScanEvent(CamelModel):
    type: Literal["stage", "partial", "needs_input", "done", "error"]
    stage: StreamStage | None = None
    data: Any = None


class ChatRequest(CamelModel):
    message: str | None = Field(default=None, max_length=4000)


class ChatMessageSchema(CamelModel):
    id: str
    question: str
    answer: str
    provider: str | None = None
    created_at: datetime


class ScanChatResponse(CamelModel):
    scan_id: str
    title: str
    category: Category
    extracted_text: str
    messages: list[ChatMessageSchema]
    latest_answer: str | None = None
