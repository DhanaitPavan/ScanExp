from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.core.errors import ProblemError
from app.db.models.knowledge import CanonicalIngredient
from app.db.models.scan import Scan
from app.db.models.user import User
from app.db.session import get_db
from app.pipeline.ingredient_catalog import CATALOG_BY_ID
from app.retrieval.base import RetrievedPassage, SourceQuery
from app.retrieval.orchestrator import IngredientEvidenceBundle, RetrievalOrchestrator
from app.retrieval.rag import RagContextBuilder
from app.services.rate_limit import limit_retrieval_requests
from app.schemas.report import Reference
from app.schemas.retrieval import (
    RagContextSchema,
    RetrievalSourceInfo,
    RetrievalSourcesResponse,
    RetrieveIngredientRequest,
    RetrieveIngredientResponse,
    RetrieveScanRequest,
    RetrieveScanResponse,
    SourceStatusSchema,
)

router = APIRouter(prefix="/retrieval", tags=["retrieval"])


def get_retrieval_orchestrator(settings: Settings = Depends(get_settings)) -> RetrievalOrchestrator:
    return RetrievalOrchestrator(settings=settings)


def _passage_to_reference(passage: RetrievedPassage) -> Reference:
    return Reference(
        citation_id=passage.citation_id,
        source=passage.source,
        source_kind=passage.source_kind,
        title=passage.title,
        identifier=passage.identifier,
        date=passage.published_date,
        excerpt=passage.excerpt,
        study_type=passage.study_type,
        evidence_grade=passage.evidence_grade,
        url=passage.url,
        retrieved_at=passage.retrieved_at,
    )


def _bundle_to_response(
    bundle: IngredientEvidenceBundle,
    *,
    query_text: str,
    rag_builder: RagContextBuilder,
) -> RetrieveIngredientResponse:
    rag = rag_builder.build_context(
        bundle.all_passages,
        query_text=query_text or bundle.name,
    )
    return RetrieveIngredientResponse(
        canonical_id=bundle.canonical_id,
        name=bundle.name,
        category=bundle.category,
        cache_hit=bundle.cache_hit,
        regulatory=[_passage_to_reference(p) for p in bundle.regulatory_passages],
        scientific_research=[_passage_to_reference(p) for p in bundle.scientific_passages],
        chemical_database=[_passage_to_reference(p) for p in bundle.chemical_passages],
        source_statuses=[
            SourceStatusSchema(
                source_id=s.source_id,
                source_name=s.source_name,
                source_kind=s.source_kind,
                status=s.status,
                passage_count=s.passage_count,
                error=s.error,
                retrieved_at=s.retrieved_at,
            )
            for s in bundle.source_statuses
        ],
        data_gaps=bundle.data_gaps,
        rag_context=RagContextSchema(
            system_instructions=rag.system_instructions,
            context_text=rag.context_text,
            allowed_citation_ids=rag.allowed_citation_ids,
            regulatory_count=rag.regulatory_count,
            scientific_count=rag.scientific_count,
            chemical_count=rag.chemical_count,
            truncated=rag.truncated,
        ),
    )


@router.get("/sources", response_model=RetrievalSourcesResponse)
async def list_retrieval_sources(
    orchestrator: RetrievalOrchestrator = Depends(get_retrieval_orchestrator),
) -> RetrievalSourcesResponse:
    """List all configured modular scientific and regulatory evidence connectors."""
    return RetrievalSourcesResponse(
        items=[
            RetrievalSourceInfo(
                source_id=c.source_id,
                source_name=c.source_name,
                source_kind=c.source_kind,
                supported_categories=sorted(c.supported_categories),
                base_url=c.base_url,
            )
            for c in orchestrator.connectors
        ]
    )


@router.post(
    "/ingredients/{canonical_id}",
    response_model=RetrieveIngredientResponse,
    dependencies=[Depends(limit_retrieval_requests)],
)
async def retrieve_ingredient_evidence(
    canonical_id: str,
    body: RetrieveIngredientRequest,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    orchestrator: RetrievalOrchestrator = Depends(get_retrieval_orchestrator),
) -> RetrieveIngredientResponse:
    """Retrieve and cache evidence for a canonical ingredient using synonyms and identifiers."""
    row = await db.get(CanonicalIngredient, canonical_id)
    if row is not None:
        query = SourceQuery(
            canonical_id=row.canonical_id,
            name=row.name,
            synonyms=tuple(row.synonyms or []),
            identifiers=dict(row.identifiers or {}),
            category=body.category,
            max_results=settings.retrieval_max_passages_per_source,
        )
    else:
        entry = CATALOG_BY_ID.get(canonical_id)
        if entry is None:
            raise ProblemError(
                status_code=status.HTTP_404_NOT_FOUND,
                title="Ingredient not found",
                detail=f"No canonical ingredient matches '{canonical_id}'.",
                code="ingredient_not_found",
            )
        query = SourceQuery(
            canonical_id=entry.canonical_id,
            name=entry.name,
            synonyms=tuple(entry.all_synonyms()),
            identifiers=dict(entry.identifiers),
            category=body.category,
            max_results=settings.retrieval_max_passages_per_source,
        )

    source_filter = set(body.source_ids) if body.source_ids else None
    bundle = await orchestrator.retrieve_for_ingredient(
        db,
        query,
        force_refresh=body.force_refresh,
        source_ids=source_filter,
    )
    await db.commit()
    return _bundle_to_response(bundle, query_text=body.query_text, rag_builder=RagContextBuilder())


@router.post(
    "/scans/{scan_id}",
    response_model=RetrieveScanResponse,
    dependencies=[Depends(limit_retrieval_requests)],
)
async def retrieve_scan_evidence(
    scan_id: str,
    body: RetrieveScanRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    orchestrator: RetrievalOrchestrator = Depends(get_retrieval_orchestrator),
) -> RetrieveScanResponse:
    """Retrieve evidence and assemble RAG context for all resolved ingredients in an owned scan."""
    stmt = (
        select(Scan)
        .options(selectinload(Scan.ingredients))
        .where(Scan.id == scan_id)
    )
    scan = (await db.execute(stmt)).scalar_one_or_none()
    if scan is None or scan.owner_id != user.id:
        raise ProblemError(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Scan not found",
            code="scan_not_found",
        )

    rag_builder = RagContextBuilder()
    source_filter = set(body.source_ids) if body.source_ids else None
    seen_canonical: set[str] = set()
    bundles: list[IngredientEvidenceBundle] = []
    responses: list[RetrieveIngredientResponse] = []
    combined_passages: list[RetrievedPassage] = []
    seen_citations: set[str] = set()

    for item in scan.ingredients:
        if item.status != "resolved" or not item.canonical_id:
            continue
        if item.canonical_id in seen_canonical:
            continue
        seen_canonical.add(item.canonical_id)

        entry = CATALOG_BY_ID.get(item.canonical_id)
        name = entry.name if entry else (item.canonical_name or item.raw_text)
        synonyms = tuple(entry.all_synonyms()) if entry else (item.raw_text,)
        identifiers = dict(item.identifiers or (entry.identifiers if entry else {}))

        query = SourceQuery(
            canonical_id=item.canonical_id,
            name=name,
            synonyms=synonyms,
            identifiers=identifiers,
            category=scan.category,  # type: ignore[arg-type]
            max_results=settings.retrieval_max_passages_per_source,
        )
        bundle = await orchestrator.retrieve_for_ingredient(
            db,
            query,
            force_refresh=body.force_refresh,
            source_ids=source_filter,
        )
        bundles.append(bundle)
        responses.append(_bundle_to_response(bundle, query_text=body.query_text, rag_builder=rag_builder))
        for passage in bundle.all_passages:
            if passage.citation_id not in seen_citations:
                seen_citations.add(passage.citation_id)
                combined_passages.append(passage)

    scan.pipeline_state = "retrieved" if bundles else scan.pipeline_state
    await db.commit()

    combined_rag = rag_builder.build_context(
        combined_passages,
        query_text=body.query_text or scan.title,
        max_passages=20,
    )
    return RetrieveScanResponse(
        scan_id=scan.id,
        category=scan.category,  # type: ignore[arg-type]
        ingredients=responses,
        total_references=len(combined_passages),
        regulatory_count=sum(1 for p in combined_passages if p.source_kind == "regulatory"),
        scientific_count=sum(
            1 for p in combined_passages if p.source_kind in {"scientific_research", "authoritative_monograph"}
        ),
        chemical_count=sum(1 for p in combined_passages if p.source_kind == "chemical_database"),
        rag_context=RagContextSchema(
            system_instructions=combined_rag.system_instructions,
            context_text=combined_rag.context_text,
            allowed_citation_ids=combined_rag.allowed_citation_ids,
            regulatory_count=combined_rag.regulatory_count,
            scientific_count=combined_rag.scientific_count,
            chemical_count=combined_rag.chemical_count,
            truncated=combined_rag.truncated,
        ),
    )
