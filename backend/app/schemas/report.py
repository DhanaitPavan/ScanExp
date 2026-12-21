from datetime import datetime

from pydantic import Field

from app.schemas.common import CamelModel, Category, ClaimCertainty, ConcernLevel, EvidenceGrade


class Claim(CamelModel):
    id: str
    text: str
    certainty: ClaimCertainty
    citation_ids: list[str]


class IngredientIdentifiers(CamelModel):
    inci: str | None = None
    cas: str | None = None
    e_number: str | None = None
    unii: str | None = None


class EvidenceSummary(CamelModel):
    grade: EvidenceGrade
    study_types: list[str]
    confidence: str


class IngredientFacets(CamelModel):
    benefits: list[Claim] = Field(default_factory=list)
    side_effects: list[Claim] = Field(default_factory=list)
    toxicity: list[Claim] = Field(default_factory=list)
    exposure: list[Claim] = Field(default_factory=list)
    interactions: list[Claim] = Field(default_factory=list)
    natural_sources: list[Claim] = Field(default_factory=list)
    alternatives: list[Claim] = Field(default_factory=list)
    precautions: list[Claim] = Field(default_factory=list)


class IngredientReport(CamelModel):
    canonical_id: str
    name: str
    synonyms: list[str]
    identifiers: IngredientIdentifiers
    functions: list[str]
    position: int
    concern_level: ConcernLevel
    rule_trace: list[str]
    evidence: EvidenceSummary
    facets: IngredientFacets
    data_gaps: list[str]


class Reference(CamelModel):
    citation_id: str
    source: str
    source_kind: str | None = None
    title: str
    identifier: str
    date: str
    excerpt: str
    study_type: str
    evidence_grade: EvidenceGrade
    url: str | None = None
    retrieved_at: datetime | None = None


class RuleResult(CamelModel):
    rule: str
    result: str
    detail: str


class ReportMeta(CamelModel):
    scan_id: str
    title: str
    category: Category
    generated_at: datetime
    corpus_snapshot_id: str
    prompt_versions: dict[str, str]
    disclaimer_version: str


class ReportInputQuality(CamelModel):
    image_count: int
    region_coverage: float
    unreadable_regions: int
    unresolved_ingredients: int


class ReportSummary(CamelModel):
    short_answer: str
    key_findings: list[Claim]
    overall_concern: ConcernLevel
    rule_trace: list[str]
    top_precautions: list[Claim]


class ReportFormulation(CamelModel):
    cumulative_exposure: list[Claim]
    duplicated_actives: list[str]
    interactions: list[Claim]
    rule_results: list[RuleResult]
    rule_trace: list[str]


class Report(CamelModel):
    meta: ReportMeta
    input_quality: ReportInputQuality
    summary: ReportSummary
    ingredients: list[IngredientReport]
    formulation: ReportFormulation
    references: list[Reference]
    limitations: list[str]
    safety_notices: list[str]


class FollowUpQuestionRequest(CamelModel):
    question: str = Field(min_length=2, max_length=500)


class FollowUpQuestionResponse(CamelModel):
    id: str | None = None
    question: str | None = None
    answer: str
    citation_ids: list[str]
    refused: bool
    reason: str | None = None
    created_at: datetime | None = None


class FollowUpQuestionListResponse(CamelModel):
    items: list[FollowUpQuestionResponse]


class FeedbackRequest(CamelModel):
    scan_id: str
    claim_id: str | None = None
    message: str = Field(min_length=3, max_length=2000)


class FeedbackResponse(CamelModel):
    id: str
