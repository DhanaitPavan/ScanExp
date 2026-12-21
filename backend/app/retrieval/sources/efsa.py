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


class EfsaConnector:
    """EFSA OpenFoodTox / European Food Safety Authority regulatory connector.

    Queries the EFSA public OpenFoodTox API when reachable. If the upstream
    service is unavailable or returns no matching record, reports status honestly
    without fabricating regulatory limits or ADIs.
    """

    source_id = "efsa"
    source_name = "EFSA (European Food Safety Authority)"
    source_kind: SourceKind = "regulatory"
    supported_categories: frozenset[Category] = frozenset({"food", "supplements"})
    base_url = "https://openapi.efsa.europa.eu/openfoodtox/v1"

    async def fetch(self, query: SourceQuery, client: httpx.AsyncClient) -> SourceFetchResult:
        # Prefer E-number or CAS identifier for food additives, then canonical name
        terms: list[str] = []
        if query.identifiers.get("eNumber"):
            terms.append(query.identifiers["eNumber"])
        if query.identifiers.get("cas"):
            terms.append(query.identifiers["cas"])
        terms.extend(query.search_terms(limit=2))

        last_error: str | None = None
        for term in terms:
            try:
                resp = await client.get(
                    f"{self.base_url}/substances",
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

            items = payload.get("items") or payload.get("data") or []
            if not items:
                continue

            passages: list[RetrievedPassage] = []
            now = utcnow()
            for item in items[: query.max_results]:
                sub_id = str(item.get("id") or item.get("efsaId") or item.get("casNumber") or "").strip()
                if not sub_id:
                    continue
                title = str(item.get("name") or item.get("substanceName") or query.name)
                ref_val = str(item.get("referenceValue") or "").strip()
                opinion_url = item.get("url") or f"https://www.efsa.europa.eu/en/search?s={quote(term, safe='')}"
                identifier = f"EFSA:{sub_id}"
                excerpt_parts = [f"EFSA regulatory substance assessment ({identifier}) for '{title}'."]
                if ref_val:
                    excerpt_parts.append(f"Reference value: {ref_val}.")
                else:
                    excerpt_parts.append("No numeric ADI/TDI reference value was returned in this payload.")
                passages.append(
                    RetrievedPassage(
                        citation_id=build_citation_id(self.source_id, identifier),
                        source_id=self.source_id,
                        source=self.source_name,
                        source_kind=self.source_kind,
                        title=f"EFSA Assessment: {title}",
                        identifier=identifier,
                        published_date=str(item.get("publishedDate") or now.strftime("%Y-%m-%d"))[:10],
                        excerpt=truncate_excerpt(" ".join(excerpt_parts)),
                        study_type="Regulatory risk assessment",
                        evidence_grade="high",
                        url=str(opinion_url),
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
