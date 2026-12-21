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


class DailyMedConnector:
    """NLM DailyMed v2 REST API connector (official SPL drug labeling)."""

    source_id = "dailymed"
    source_name = "DailyMed (NLM)"
    source_kind: SourceKind = "regulatory"
    supported_categories: frozenset[Category] = frozenset({"medicines", "cosmetics", "supplements"})
    base_url = "https://dailymed.nlm.nih.gov/dailymed/services/v2"

    async def fetch(self, query: SourceQuery, client: httpx.AsyncClient) -> SourceFetchResult:
        terms = query.search_terms(limit=2)
        last_error: str | None = None

        for term in terms:
            try:
                resp = await client.get(
                    f"{self.base_url}/spls.json",
                    params={"drug_name": term, "pagesize": query.max_results},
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

            entries = payload.get("data") or []
            if not entries:
                continue

            passages: list[RetrievedPassage] = []
            now = utcnow()
            for entry in entries[: query.max_results]:
                setid = str(entry.get("setid") or "").strip()
                if not setid:
                    continue
                title = str(entry.get("title") or query.name)
                published = str(entry.get("published_date") or now.strftime("%Y-%m-%d"))[:32]
                identifier = f"SPL:{setid}"
                excerpt = truncate_excerpt(
                    f"Official DailyMed Structured Product Label ({identifier}) matching '{term}': {title}. "
                    f"Published date: {published}. Review full labeling for approved indications, warnings, and contraindications."
                )
                passages.append(
                    RetrievedPassage(
                        citation_id=build_citation_id(self.source_id, identifier),
                        source_id=self.source_id,
                        source=self.source_name,
                        source_kind=self.source_kind,
                        title=f"DailyMed SPL Label: {title}",
                        identifier=identifier,
                        published_date=published,
                        excerpt=excerpt,
                        study_type="Official drug labeling",
                        evidence_grade="high",
                        url=f"https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid={setid}",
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
