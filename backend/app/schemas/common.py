from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

T = TypeVar("T")

Category = Literal["cosmetics", "food", "medicines", "supplements", "other"]
EvidenceGrade = Literal["high", "moderate", "low", "very_low", "insufficient"]
ConcernLevel = Literal["restricted", "elevated", "caution", "none_found", "insufficient"]
ClaimCertainty = Literal["established", "uncertain"]
PipelineState = Literal[
    "created",
    "uploaded",
    "ocr_done",
    "segmented",
    "normalized",
    "confirmed",
    "retrieved",
    "analysed",
    "validated",
    "reported",
]
ScanStatus = Literal["created", "processing", "needs_input", "complete", "failed"]
RegionType = Literal[
    "ingredients",
    "actives",
    "supplement_facts",
    "nutrition_facts",
    "warnings",
    "directions",
    "claims",
    "noise",
]
StreamStage = Literal["uploading", "reading", "identifying", "retrieving", "analysing", "writing"]
ResolutionStatus = Literal["resolved", "uncertain", "unresolved", "unknown"]
IngredientRole = Literal["active", "inactive", "nutrient", "food_additive", "warning", "other"]
IngredientMatchType = Literal[
    "exact_common",
    "exact_scientific",
    "exact_chemical",
    "exact_synonym",
    "exact_abbreviation",
    "exact_identifier",
    "fuzzy_candidate",
    "ambiguous_alias",
    "user_confirmed",
    "none",
]


class CamelModel(BaseModel):
    """Base schema serializing snake_case Python fields to camelCase JSON."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class Paginated(CamelModel, Generic[T]):
    items: list[T]
    next_cursor: str | None = None


class ProblemDetail(CamelModel):
    type: str | None = None
    title: str
    status: int
    detail: str | None = None
    code: str | None = None
    request_id: str | None = None


class HealthComponent(CamelModel):
    status: Literal["ok", "degraded", "unavailable"]
    detail: str | None = None


class HealthResponse(CamelModel):
    status: Literal["ok", "degraded"]
    service: str
    environment: str
    version: str
    timestamp: str
    checks: dict[str, HealthComponent]
