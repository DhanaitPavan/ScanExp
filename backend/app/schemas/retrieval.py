from datetime import datetime
from typing import Literal

from pydantic import Field

from app.schemas.common import CamelModel, Category
from app.schemas.report import Reference

SourceKindLiteral = Literal[
    "regulatory",
    "scientific_research",
    "chemical_database",
    "authoritative_monograph",
]


class RetrievalSourceInfo(CamelModel):
    source_id: str
    source_name: str
    source_kind: SourceKindLiteral
    supported_categories: list[Category]
    base_url: str


class RetrievalSourcesResponse(CamelModel):
    items: list[RetrievalSourceInfo]


class SourceStatusSchema(CamelModel):
    source_id: str
    source_name: str
    source_kind: SourceKindLiteral
    status: Literal["ok", "empty", "unavailable", "cached", "skipped"]
    passage_count: int = 0
    error: str | None = None
    retrieved_at: datetime | None = None


class RagContextSchema(CamelModel):
    system_instructions: str
    context_text: str
    allowed_citation_ids: list[str] = Field(default_factory=list)
    regulatory_count: int = 0
    scientific_count: int = 0
    chemical_count: int = 0
    truncated: bool = False


class RetrieveIngredientRequest(CamelModel):
    category: Category = "other"
    force_refresh: bool = False
    source_ids: list[str] | None = None
    query_text: str = Field(default="", max_length=300)


class RetrieveIngredientResponse(CamelModel):
    canonical_id: str
    name: str
    category: Category
    cache_hit: bool
    regulatory: list[Reference]
    scientific_research: list[Reference]
    chemical_database: list[Reference]
    source_statuses: list[SourceStatusSchema]
    data_gaps: list[str]
    rag_context: RagContextSchema


class RetrieveScanRequest(CamelModel):
    force_refresh: bool = False
    source_ids: list[str] | None = None
    query_text: str = Field(default="", max_length=300)


class RetrieveScanResponse(CamelModel):
    scan_id: str
    category: Category
    ingredients: list[RetrieveIngredientResponse]
    total_references: int
    regulatory_count: int
    scientific_count: int
    chemical_count: int
    rag_context: RagContextSchema
