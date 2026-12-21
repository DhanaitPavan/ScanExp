from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
from typing import Literal, Protocol

import httpx

from app.schemas.common import Category, EvidenceGrade

SourceKind = Literal[
    "regulatory",
    "scientific_research",
    "chemical_database",
    "authoritative_monograph",
]

SourceFetchState = Literal["ok", "empty", "unavailable", "cached", "skipped"]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def build_citation_id(source_id: str, identifier: str) -> str:
    """Create a deterministic, URL-safe citation identifier for caching and deduplication."""
    digest = hashlib.sha256(f"{source_id}:{identifier}".encode("utf-8")).hexdigest()[:12]
    prefix = "".join(ch for ch in source_id.upper() if ch.isalnum())[:6] or "SRC"
    return f"{prefix}-{digest}"


def truncate_excerpt(text: str, max_chars: int = 900) -> str:
    cleaned = " ".join((text or "").split())
    if len(cleaned) <= max_chars:
        return cleaned
    return cleaned[: max_chars - 1].rstrip() + "…"


@dataclass(frozen=True)
class SourceQuery:
    """Canonical ingredient identity passed to every modular evidence source connector."""

    canonical_id: str
    name: str
    synonyms: tuple[str, ...] = ()
    identifiers: dict[str, str] = field(default_factory=dict)
    category: Category = "other"
    max_results: int = 3

    def search_terms(self, limit: int = 4) -> list[str]:
        """Return ordered lookup terms prioritizing canonical name, INCI, and unique synonyms."""
        seen: set[str] = set()
        terms: list[str] = []
        candidates = [self.name]
        if self.identifiers.get("inci"):
            candidates.append(self.identifiers["inci"])
        candidates.extend(self.synonyms)
        for item in candidates:
            cleaned = item.strip()
            low = cleaned.lower()
            if cleaned and low not in seen:
                seen.add(low)
                terms.append(cleaned)
            if len(terms) >= limit:
                break
        return terms


@dataclass
class RetrievedPassage:
    """Normalized passage returned by a trusted source connector."""

    citation_id: str
    source_id: str
    source: str
    source_kind: SourceKind
    title: str
    identifier: str
    published_date: str
    excerpt: str
    study_type: str
    evidence_grade: EvidenceGrade
    url: str | None
    retrieved_at: datetime
    ingredient_id: str | None = None
    query_terms: list[str] = field(default_factory=list)


@dataclass
class SourceStatus:
    """Per-source health & outcome record for transparent error reporting."""

    source_id: str
    source_name: str
    source_kind: SourceKind
    status: SourceFetchState
    passage_count: int = 0
    error: str | None = None
    retrieved_at: datetime | None = None


@dataclass
class SourceFetchResult:
    source_id: str
    source_name: str
    source_kind: SourceKind
    status: SourceFetchState
    passages: list[RetrievedPassage] = field(default_factory=list)
    error: str | None = None


class EvidenceSourceConnector(Protocol):
    """Uniform interface implemented by every trusted-source integration."""

    source_id: str
    source_name: str
    source_kind: SourceKind
    supported_categories: frozenset[Category]
    base_url: str

    async def fetch(
        self,
        query: SourceQuery,
        client: httpx.AsyncClient,
    ) -> SourceFetchResult: ...
