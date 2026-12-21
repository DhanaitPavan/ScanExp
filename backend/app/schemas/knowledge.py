from app.schemas.common import CamelModel, Category, EvidenceGrade
from app.schemas.report import Claim, EvidenceSummary, IngredientIdentifiers, Reference


class IngredientSearchItem(CamelModel):
    canonical_id: str
    name: str
    synonyms: list[str]


class IngredientSearchResponse(CamelModel):
    items: list[IngredientSearchItem]


class IngredientDetail(CamelModel):
    canonical_id: str
    name: str
    synonyms: list[str]
    identifiers: IngredientIdentifiers
    functions: list[str]
    categories: list[Category]
    description: str
    evidence: EvidenceSummary
    health: list[Claim]
    warnings: list[Claim]
    data_gaps: list[str]
    references: list[Reference]


class CategoryMeta(CamelModel):
    id: Category
    label: str
    description: str
    exposure_model: str
    disclaimer: str


class CategoriesResponse(CamelModel):
    items: list[CategoryMeta]


class EvidenceGradeMeta(CamelModel):
    grade: EvidenceGrade
    label: str
    description: str


class EvidenceGradesResponse(CamelModel):
    items: list[EvidenceGradeMeta]
