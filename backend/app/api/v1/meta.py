from fastapi import APIRouter

from app.schemas.knowledge import CategoriesResponse, EvidenceGradesResponse
from app.services.meta import CATEGORY_METADATA, EVIDENCE_GRADE_METADATA

router = APIRouter(prefix="/meta", tags=["meta"])


@router.get("/categories", response_model=CategoriesResponse)
async def get_categories() -> CategoriesResponse:
    return CategoriesResponse(items=CATEGORY_METADATA)


@router.get("/evidence-grades", response_model=EvidenceGradesResponse)
async def get_evidence_grades() -> EvidenceGradesResponse:
    return EvidenceGradesResponse(items=EVIDENCE_GRADE_METADATA)
