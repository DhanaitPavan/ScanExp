from urllib.parse import quote

import httpx

from app.retrieval.base import (
    RetrievedPassage,
    SourceFetchResult,
    SourceKind,
    SourceQuery,
    build_citation_id,
    truncate_excerpt,
    utcnow,
)
from app.schemas.common import Category


class FssaiConnector:
    """FSSAI (Food Safety and Standards Authority of India) regulatory standards connector.

    FSSAI does not expose a stable public JSON REST API for additive lookups by default.
    When no custom mirror endpoint is configured via `base_url`, this connector returns
    `status="unavailable"` honestly with a reference URL rather than inventing limits.
    """

    source_id = "fssai"
    source_name = "FSSAI (India)"
    source_kind: SourceKind = "regulatory"
    supported_categories: frozenset[Category] = frozenset({"food", "supplements"})

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = (base_url or "https://www.fssai.gov.in").rstrip("/")
        self._has_json_api = base_url is not None

    async def fetch(self, query: SourceQuery, client: httpx.AsyncClient) -> SourceFetchResult:
        if not self._has_json_api:
            return SourceFetchResult(
                source_id=self.source_id,
                source_name=self.source_name,
                source_kind=self.source_kind,
                status="unavailable",
                error="FSSAI public JSON API is not configured; consult official FSSAI food additive regulations.",
            )

        terms: list[str] = []
        if query.identifiers.get("eNumber"):
            # Convert E330 -> INS 330 for FSSAI lookup
            e_num = query.identifiers["eNumber"].upper().lstrip("E").strip()
            if e_num:
                terms.append(f"INS {e_num}")
        terms.extend(query.search_terms(limit=2))

        last_error: str | None = None
        for term in terms:
            try:
                resp = await client.get(
                    f"{self.base_url}/api/additives",
                    params={"q": term, "limit": query.max_results},
                )
                if resp.status_code == 404:
                    continue
                resp.raise_for_status()
                payload = resp.json()
            except httpx.HTTPError as exc:
                last_error = f"{exc.__class__.__name__}: {str(exc)[:120]}"
                continue
            except ValueError as exc:
                last_error = f"InvalidJSON: {str(exc)[:80]}"
                continue

            items = payload.get("items") or payload.get("results") or []
            if not items:
                continue

            passages: list[RetrievedPassage] = []
            now = utcnow()
            for item in items[: query.max_results]:
                code = str(item.get("insCode") or item.get("id") or term).strip()
                title = str(item.get("name") or query.name)
                regulation = str(item.get("regulation") or "FSS (Food Products Standards and Food Additives) Regulations")
                url = item.get("url") or f"https://www.fssai.gov.in/cms/food-safety-and-standards-regulations.php?q={quote(term, safe='')}"
                identifier = f"FSSAI:{code}"
                limit_text = str(item.get("maxLevel") or "not specified in payload")
                passages.append(
                    RetrievedPassage(
                        citation_id=build_citation_id(self.source_id, identifier),
                        source_id=self.source_id,
                        source=self.source_name,
                        source_kind=self.source_kind,
                        title=f"FSSAI Standard: {title} ({code})",
                        identifier=identifier,
                        published_date=str(item.get("effectiveDate") or now.strftime("%Y-%m-%d"))[:10],
                        excerpt=truncate_excerpt(
                            f"{regulation}. Additive entry {identifier} ({title}). "
                            f"Maximum permitted level: {limit_text}."
                        ),
                        study_type="Regulatory food standard",
                        evidence_grade="high",
                        url=str(url),
                        retrieved_at=now,
                        ingredient_id=query.canonical_id,
                        query_terms=[term],
                    )
                )

            if passages:
                return SourceFetchResult(
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_kind=self.source_kind,
                    status="ok",
                    passages=passages,
                )

        if last_error:
            return SourceFetchResult(
                source_id=self.source_id,
                source_name=self.source_name,
                source_kind=self.source_kind,
                status="unavailable",
                error=last_error,
            )
        return SourceFetchResult(
            source_id=self.source_id,
            source_name=self.source_name,
            source_kind=self.source_kind,
            status="empty",
        )
