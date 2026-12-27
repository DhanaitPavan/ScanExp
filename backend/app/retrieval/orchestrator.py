import asyncio
from contextlib import nullcontext
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.logging import get_logger
from app.db.models.knowledge import CanonicalIngredient, EvidenceChunk
from app.pipeline.ingredient_catalog import CATALOG_BY_ID
from app.retrieval.base import (
    EvidenceSourceConnector,
    RetrievedPassage,
    SourceFetchResult,
    SourceQuery,
    SourceStatus,
    utcnow,
)
from app.retrieval.sources import get_default_connectors
from app.schemas.common import Category

logger = get_logger("scanexp.retrieval")


@dataclass
class IngredientEvidenceBundle:
    """Retrieved, cached, and categorized evidence for a single canonical ingredient."""

    canonical_id: str
    name: str
    category: Category
    cache_hit: bool
    regulatory_passages: list[RetrievedPassage] = field(default_factory=list)
    scientific_passages: list[RetrievedPassage] = field(default_factory=list)
    chemical_passages: list[RetrievedPassage] = field(default_factory=list)
    source_statuses: list[SourceStatus] = field(default_factory=list)
    data_gaps: list[str] = field(default_factory=list)

    @property
    def all_passages(self) -> list[RetrievedPassage]:
        return [
            *self.regulatory_passages,
            *self.scientific_passages,
            *self.chemical_passages,
        ]


def _classify_passage_bucket(passage: RetrievedPassage, bundle: IngredientEvidenceBundle) -> None:
    if passage.source_kind == "regulatory":
        bundle.regulatory_passages.append(passage)
    elif passage.source_kind in {"scientific_research", "authoritative_monograph"}:
        bundle.scientific_passages.append(passage)
    else:
        bundle.chemical_passages.append(passage)


def _chunk_to_passage(chunk: EvidenceChunk) -> RetrievedPassage:
    retrieved_at = chunk.retrieved_at
    if retrieved_at is not None and retrieved_at.tzinfo is None:
        retrieved_at = retrieved_at.replace(tzinfo=timezone.utc)
    return RetrievedPassage(
        citation_id=chunk.citation_id,
        source_id=chunk.source_id or chunk.source.lower().split()[0],
        source=chunk.source,
        source_kind=(chunk.source_kind or "scientific_research"),  # type: ignore[arg-type]
        title=chunk.title,
        identifier=chunk.identifier,
        published_date=chunk.published_date,
        excerpt=chunk.excerpt,
        study_type=chunk.study_type,
        evidence_grade=(chunk.evidence_grade or "insufficient"),  # type: ignore[arg-type]
        url=chunk.url,
        retrieved_at=retrieved_at or utcnow(),
        ingredient_id=chunk.ingredient_id,
        query_terms=list(chunk.query_terms or []),
    )


class RetrievalOrchestrator:
    """Coordinates modular trusted-source lookups with DB caching and fault isolation."""

    def __init__(
        self,
        *,
        settings: Settings,
        connectors: list[EvidenceSourceConnector] | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self._connectors = connectors if connectors is not None else get_default_connectors(settings)
        self._http_client = http_client

    @property
    def connectors(self) -> list[EvidenceSourceConnector]:
        return list(self._connectors)

    async def _load_fresh_cache(
        self,
        db: AsyncSession,
        canonical_id: str,
    ) -> list[RetrievedPassage]:
        now = utcnow()
        stmt = select(EvidenceChunk).where(EvidenceChunk.ingredient_id == canonical_id)
        rows = (await db.execute(stmt)).scalars().all()
        fresh: list[RetrievedPassage] = []
        for row in rows:
            exp = row.expires_at
            if exp is not None:
                if exp.tzinfo is None:
                    exp = exp.replace(tzinfo=timezone.utc)
                if exp <= now:
                    continue
            fresh.append(_chunk_to_passage(row))
        return fresh

    async def _ensure_ingredient(self, db: AsyncSession, query: SourceQuery) -> None:
        """Cached passages reference canonical_ingredients, which nothing else fills."""
        if await db.get(CanonicalIngredient, query.canonical_id) is not None:
            return
        entry = CATALOG_BY_ID.get(query.canonical_id)
        db.add(
            CanonicalIngredient(
                canonical_id=query.canonical_id,
                name=entry.name if entry else query.name,
                synonyms=entry.all_synonyms() if entry else list(query.synonyms),
                identifiers=dict(entry.identifiers if entry else query.identifiers),
                functions=list(entry.functions) if entry else [],
                categories=list(entry.categories) if entry else [query.category],
                description=entry.description if entry else "",
                data_gaps=["No reviewed evidence summary exists for this ingredient yet."],
            )
        )
        await db.flush()

    async def _persist_passages(
        self,
        db: AsyncSession,
        passages: list[RetrievedPassage],
    ) -> None:
        if not passages:
            return
        ttl_expires = utcnow() + timedelta(hours=self._settings.retrieval_cache_ttl_hours)
        for passage in passages:
            existing = await db.get(EvidenceChunk, passage.citation_id)
            if existing is None:
                db.add(
                    EvidenceChunk(
                        citation_id=passage.citation_id,
                        ingredient_id=passage.ingredient_id,
                        source_id=passage.source_id,
                        source=passage.source,
                        source_kind=passage.source_kind,
                        title=passage.title,
                        identifier=passage.identifier,
                        published_date=passage.published_date,
                        excerpt=passage.excerpt,
                        study_type=passage.study_type,
                        evidence_grade=passage.evidence_grade,
                        url=passage.url,
                        retrieved_at=passage.retrieved_at,
                        expires_at=ttl_expires,
                        query_terms=passage.query_terms,
                    )
                )
            else:
                existing.source = passage.source
                existing.source_id = passage.source_id
                existing.source_kind = passage.source_kind
                existing.title = passage.title
                existing.excerpt = passage.excerpt
                existing.study_type = passage.study_type
                existing.evidence_grade = passage.evidence_grade
                existing.url = passage.url
                existing.retrieved_at = passage.retrieved_at
                existing.expires_at = ttl_expires
                existing.query_terms = passage.query_terms
        await db.flush()

    async def retrieve_for_ingredient(
        self,
        db: AsyncSession,
        query: SourceQuery,
        *,
        force_refresh: bool = False,
        source_ids: set[str] | None = None,
        db_lock: asyncio.Lock | None = None,
    ) -> IngredientEvidenceBundle:
        """Look up one ingredient.

        Pass the same `db_lock` to lookups that run concurrently on one session,
        which only allows one database operation at a time.
        """
        guard = db_lock or nullcontext()
        bundle = IngredientEvidenceBundle(
            canonical_id=query.canonical_id,
            name=query.name,
            category=query.category,
            cache_hit=False,
        )

        # 1. Check DB cache first (unless caller requested force_refresh)
        if not force_refresh:
            async with guard:
                cached_passages = await self._load_fresh_cache(db, query.canonical_id)
            if source_ids:
                cached_passages = [p for p in cached_passages if p.source_id in source_ids]
            # The cache is per ingredient: drop sources that do not apply to this category.
            not_applicable = {
                c.source_id
                for c in self._connectors
                if query.category not in c.supported_categories
            }
            cached_passages = [p for p in cached_passages if p.source_id not in not_applicable]
            if cached_passages:
                bundle.cache_hit = True
                counts_by_source: dict[str, tuple[str, str, int, datetime]] = {}
                for passage in cached_passages:
                    _classify_passage_bucket(passage, bundle)
                    prev = counts_by_source.get(passage.source_id)
                    count = (prev[2] + 1) if prev else 1
                    counts_by_source[passage.source_id] = (
                        passage.source,
                        passage.source_kind,
                        count,
                        passage.retrieved_at,
                    )
                for sid, (sname, skind, count, r_at) in counts_by_source.items():
                    bundle.source_statuses.append(
                        SourceStatus(
                            source_id=sid,
                            source_name=sname,
                            source_kind=skind,  # type: ignore[arg-type]
                            status="cached",
                            passage_count=count,
                            retrieved_at=r_at,
                        )
                    )
                self._append_gap_notes(bundle)
                return bundle

        # 2. If live retrieval is disabled, record explicit data gaps without inventing evidence
        if not self._settings.retrieval_enabled_live:
            for connector in self._connectors:
                if source_ids and connector.source_id not in source_ids:
                    continue
                if query.category not in connector.supported_categories:
                    continue
                bundle.source_statuses.append(
                    SourceStatus(
                        source_id=connector.source_id,
                        source_name=connector.source_name,
                        source_kind=connector.source_kind,
                        status="skipped",
                        error="Live retrieval is disabled (RETRIEVAL_ENABLED_LIVE=false).",
                    )
                )
            self._append_gap_notes(bundle)
            return bundle

        # 3. Filter connectors applicable to this product category
        active_connectors = [
            c
            for c in self._connectors
            if query.category in c.supported_categories
            and (source_ids is None or c.source_id in source_ids)
        ]

        # 4. Run connectors concurrently with per-source fault isolation
        owns_client = self._http_client is None
        client = self._http_client or httpx.AsyncClient(
            timeout=httpx.Timeout(self._settings.retrieval_timeout_seconds),
            headers={"User-Agent": "ScanExp/0.1 (ingredient-evidence-retrieval)"},
            follow_redirects=True,
        )
        try:
            tasks = [self._safe_fetch(connector, query, client) for connector in active_connectors]
            results: list[SourceFetchResult] = await asyncio.gather(*tasks)
        finally:
            if owns_client:
                await client.aclose()

        seen_citations: set[str] = set()
        to_persist: list[RetrievedPassage] = []
        now = utcnow()
        for res in results:
            bundle.source_statuses.append(
                SourceStatus(
                    source_id=res.source_id,
                    source_name=res.source_name,
                    source_kind=res.source_kind,
                    status=res.status,
                    passage_count=len(res.passages),
                    error=res.error,
                    retrieved_at=now if res.status == "ok" else None,
                )
            )
            for passage in res.passages:
                if passage.citation_id in seen_citations:
                    continue
                seen_citations.add(passage.citation_id)
                _classify_passage_bucket(passage, bundle)
                to_persist.append(passage)

        if to_persist:
            async with guard:
                try:
                    # A savepoint, so a failed cache write loses neither what was just
                    # retrieved nor the caller's transaction.
                    async with db.begin_nested():
                        await self._ensure_ingredient(db, query)
                        await self._persist_passages(db, to_persist)
                except SQLAlchemyError as exc:
                    logger.warning(
                        "Could not cache evidence",
                        extra={
                            "fields": {
                                "canonical_id": query.canonical_id,
                                "error": exc.__class__.__name__,
                            }
                        },
                    )
        self._append_gap_notes(bundle)

        logger.info(
            "Evidence retrieval complete",
            extra={
                "fields": {
                    "canonical_id": query.canonical_id,
                    "category": query.category,
                    "regulatory": len(bundle.regulatory_passages),
                    "scientific": len(bundle.scientific_passages),
                    "chemical": len(bundle.chemical_passages),
                    "sources": len(bundle.source_statuses),
                }
            },
        )
        return bundle

    async def _safe_fetch(
        self,
        connector: EvidenceSourceConnector,
        query: SourceQuery,
        client: httpx.AsyncClient,
    ) -> SourceFetchResult:
        try:
            return await asyncio.wait_for(
                connector.fetch(query, client),
                timeout=self._settings.retrieval_timeout_seconds + 1.0,
            )
        except asyncio.TimeoutError:
            return SourceFetchResult(
                source_id=connector.source_id,
                source_name=connector.source_name,
                source_kind=connector.source_kind,
                status="unavailable",
                error="Timed out waiting for source response.",
            )
        except Exception as exc:  # pragma: no cover - defensive isolation
            logger.warning(
                "Connector raised unexpected error",
                extra={"fields": {"source": connector.source_id, "error": exc.__class__.__name__}},
            )
            return SourceFetchResult(
                source_id=connector.source_id,
                source_name=connector.source_name,
                source_kind=connector.source_kind,
                status="unavailable",
                error=exc.__class__.__name__,
            )

    @staticmethod
    def _append_gap_notes(bundle: IngredientEvidenceBundle) -> None:
        if not bundle.regulatory_passages:
            bundle.data_gaps.append("No regulatory records were retrieved for this ingredient.")
        if not bundle.scientific_passages:
            bundle.data_gaps.append("No peer-reviewed research or authoritative monograph passages were retrieved.")
        unavailable = [s.source_name for s in bundle.source_statuses if s.status == "unavailable"]
        if unavailable:
            bundle.data_gaps.append(
                f"Unavailable sources during retrieval: {', '.join(unavailable)}."
            )
