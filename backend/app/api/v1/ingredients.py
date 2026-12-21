from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import ProblemError
from app.db.models.knowledge import CanonicalIngredient
from app.db.session import get_db
from app.pipeline.ingredient_catalog import CATALOG_BY_ID
from app.pipeline.ingredient_identifier import search_catalog
from app.schemas.common import Category
from app.schemas.knowledge import IngredientDetail, IngredientSearchItem, IngredientSearchResponse
from app.schemas.report import Claim, EvidenceSummary, IngredientIdentifiers, Reference

router = APIRouter(prefix="/ingredients", tags=["ingredients"])


@router.get("/search", response_model=IngredientSearchResponse)
async def search_ingredients(
    q: str = Query(default="", max_length=200),
    category: Category | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> IngredientSearchResponse:
    query = q.strip().lower()
    stmt = select(CanonicalIngredient).order_by(CanonicalIngredient.name.asc()).limit(limit * 3 if category else limit)
    if query:
        stmt = stmt.where(CanonicalIngredient.name.ilike(f"%{query}%"))
    rows = (await db.execute(stmt)).scalars().all()
    if category:
        rows = [row for row in rows if category in (row.categories or [])]

    items: list[IngredientSearchItem] = []
    seen_ids: set[str] = set()
    for row in rows:
        items.append(
            IngredientSearchItem(
                canonical_id=row.canonical_id,
                name=row.name,
                synonyms=list(row.synonyms or []),
            )
        )
        seen_ids.add(row.canonical_id)

    # Supplement with curated canonical catalog (matches common, scientific, chemical, synonyms, abbreviations, IDs)
    if len(items) < limit:
        for entry in search_catalog(q, category=category, limit=limit):
            if entry.canonical_id in seen_ids:
                continue
            items.append(
                IngredientSearchItem(
                    canonical_id=entry.canonical_id,
                    name=entry.name,
                    synonyms=entry.all_synonyms(),
                )
            )
            seen_ids.add(entry.canonical_id)
            if len(items) >= limit:
                break

    return IngredientSearchResponse(items=items[:limit])


@router.get("/{canonical_id}", response_model=IngredientDetail)
async def get_ingredient(
    canonical_id: str,
    db: AsyncSession = Depends(get_db),
) -> IngredientDetail:
    stmt = (
        select(CanonicalIngredient)
        .options(selectinload(CanonicalIngredient.chunks))
        .where(CanonicalIngredient.canonical_id == canonical_id)
    )
    row = (await db.execute(stmt)).scalar_one_or_none()
    if row is None:
        entry = CATALOG_BY_ID.get(canonical_id)
        if entry is None:
            raise ProblemError(
                status_code=status.HTTP_404_NOT_FOUND,
                title="Ingredient not found",
                detail=f"No canonical ingredient matches '{canonical_id}'.",
                code="ingredient_not_found",
            )
        return IngredientDetail(
            canonical_id=entry.canonical_id,
            name=entry.name,
            synonyms=entry.all_synonyms(),
            identifiers=IngredientIdentifiers.model_validate(entry.identifiers or {}),
            functions=list(entry.functions),
            categories=list(entry.categories),  # type: ignore[arg-type]
            description=entry.description,
            evidence=EvidenceSummary(
                grade="insufficient",
                study_types=[],
                confidence="Catalog identity matched; scientific evidence corpus not loaded yet.",
            ),
            health=[],
            warnings=[],
            data_gaps=["Scientific literature and regulatory evidence chunks have not been ingested yet."],
            references=[],
        )

    evidence = row.evidence_summary or {
        "grade": "insufficient",
        "studyTypes": [],
        "confidence": "No corpus entry loaded yet",
    }
    return IngredientDetail(
        canonical_id=row.canonical_id,
        name=row.name,
        synonyms=list(row.synonyms or []),
        identifiers=IngredientIdentifiers.model_validate(row.identifiers or {}),
        functions=list(row.functions or []),
        categories=list(row.categories or []),  # type: ignore[arg-type]
        description=row.description,
        evidence=EvidenceSummary.model_validate(evidence),
        health=[Claim.model_validate(c) for c in (row.health_claims or [])],
        warnings=[Claim.model_validate(c) for c in (row.warnings or [])],
        data_gaps=list(row.data_gaps or []),
        references=[
            Reference(
                citation_id=chunk.citation_id,
                source=chunk.source,
                title=chunk.title,
                identifier=chunk.identifier,
                date=chunk.published_date,
                excerpt=chunk.excerpt,
                study_type=chunk.study_type,
                evidence_grade=chunk.evidence_grade,  # type: ignore[arg-type]
                url=chunk.url,
            )
            for chunk in row.chunks
        ],
    )
