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


class OpenFdaConnector:
    """US FDA openFDA API connector (regulatory drug labeling & UNII/substance lookup)."""

    source_id = "fda"
    source_name = "US FDA (openFDA)"
    source_kind: SourceKind = "regulatory"
    supported_categories: frozenset[Category] = frozenset({"medicines", "cosmetics", "food", "supplements"})
    base_url = "https://api.fda.gov"

    def __init__(self, api_key: str | None = None) -> None:
        self._api_key = api_key

    async def fetch(self, query: SourceQuery, client: httpx.AsyncClient) -> SourceFetchResult:
        # Build safe openFDA search expressions preferring UNII identifier, then canonical name
        search_exprs: list[tuple[str, str]] = []
        if query.identifiers.get("unii"):
            unii = query.identifiers["unii"].strip()
            search_exprs.append((unii, f'openfda.unii:"{unii}"'))
        for term in query.search_terms(limit=2):
            safe_term = term.replace('"', "")
            search_exprs.append((term, f'openfda.substance_name:"{safe_term}"'))

        last_error: str | None = None
        for term, search_expr in search_exprs:
            params: dict[str, str | int] = {
                "search": search_expr,
                "limit": query.max_results,
            }
            if self._api_key:
                params["api_key"] = self._api_key

            try:
                resp = await client.get(f"{self.base_url}/drug/label.json", params=params)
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

            results = payload.get("results") or []
            if not results:
                continue

            passages: list[RetrievedPassage] = []
            now = utcnow()
            for item in results[: query.max_results]:
                label_id = str(item.get("set_id") or item.get("id") or "").strip()
                if not label_id:
                    continue
                openfda = item.get("openfda") or {}
                brand = ", ".join(openfda.get("brand_name") or []) or query.name
                warnings = item.get("warnings") or item.get("boxed_warning") or item.get("warnings_and_cautions") or []
                active_ing = item.get("active_ingredient") or []
                excerpt_text = (
                    (warnings[0] if warnings else "")
                    or (active_ing[0] if active_ing else "")
                    or f"FDA official labeling entry for {brand}."
                )
                eff_date = str(item.get("effective_time") or "")
                if len(eff_date) == 8 and eff_date.isdigit():
                    eff_date = f"{eff_date[:4]}-{eff_date[4:6]}-{eff_date[6:]}"
                identifier = f"FDA-LABEL:{label_id}"
                passages.append(
                    RetrievedPassage(
                        citation_id=build_citation_id(self.source_id, identifier),
                        source_id=self.source_id,
                        source=self.source_name,
                        source_kind=self.source_kind,
                        title=f"FDA Regulatory Label: {brand}",
                        identifier=identifier,
                        published_date=eff_date or now.strftime("%Y-%m-%d"),
                        excerpt=truncate_excerpt(excerpt_text),
                        study_type="Regulatory drug labeling",
                        evidence_grade="high",
                        url=f"https://api.fda.gov/drug/label.json?search=set_id:{label_id}",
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
