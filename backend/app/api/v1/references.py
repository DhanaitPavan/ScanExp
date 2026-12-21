from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ProblemError
from app.db.models.knowledge import EvidenceChunk
from app.db.session import get_db
from app.schemas.report import Reference

router = APIRouter(prefix="/references", tags=["references"])


@router.get("/{chunk_id}", response_model=Reference)
async def get_reference(
    chunk_id: str,
    db: AsyncSession = Depends(get_db),
) -> Reference:
    stmt = select(EvidenceChunk).where(EvidenceChunk.citation_id == chunk_id)
    chunk = (await db.execute(stmt)).scalar_one_or_none()
    if chunk is None:
        raise ProblemError(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Reference not found",
            detail=f"No evidence reference matches '{chunk_id}'.",
            code="reference_not_found",
        )
    return Reference(
        citation_id=chunk.citation_id,
        source=chunk.source,
        source_kind=chunk.source_kind,
        title=chunk.title,
        identifier=chunk.identifier,
        date=chunk.published_date,
        excerpt=chunk.excerpt,
        study_type=chunk.study_type,
        evidence_grade=chunk.evidence_grade,  # type: ignore[arg-type]
        url=chunk.url,
        retrieved_at=chunk.retrieved_at,
    )
