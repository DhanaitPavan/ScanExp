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


class NihOdsConnector:
    """NIH Office of Dietary Supplements (ODS) & DSLD authoritative fact-sheet connector."""

    source_id = "nih_ods"
    source_name = "NIH Office of Dietary Supplements"
    source_kind: SourceKind = "authoritative_monograph"
    supported_categories: frozenset[Category] = frozenset({"supplements", "food"})
    base_url = "https://api.ods.od.nih.gov/dsld/v9"

    async def fetch(self, query: SourceQuery, client: httpx.AsyncClient) -> SourceFetchResult:
        terms = query.search_terms(limit=2)
        last_error: str | None = None

        for term in terms:
            try:
                resp = await client.get(
                    f"{self.base_url}/search-filter",
                    params={"q": term, "size": query.max_results},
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

            hits = payload.get("hits") or payload.get("data") or []
            if not hits:
                continue

            passages: list[RetrievedPassage] = []
            now = utcnow()
            for hit in hits[: query.max_results]:
                source_obj = hit.get("_source", hit) if isinstance(hit, dict) else {}
                dsld_id = str(
                    source_obj.get("id")
                    or source_obj.get("dsldId")
                    or hit.get("_id")
                    or ""
                ).strip()
                if not dsld_id:
                    continue
                product_name = str(source_obj.get("fullName") or source_obj.get("productName") or term)
                brand = str(source_obj.get("brandName") or "").strip()
                product_type = str(source_obj.get("productType", {}).get("langualCodeDescription", "") if isinstance(source_obj.get("productType"), dict) else source_obj.get("productType") or "")
                identifier = f"DSLD:{dsld_id}"
                excerpt_parts = [f"NIH DSLD supplement label record {identifier} matching '{term}': {product_name}."]
                if brand:
                    excerpt_parts.append(f"Listed manufacturer/brand: {brand}.")
                if product_type:
                    excerpt_parts.append(f"Product type: {product_type}.")
                excerpt_parts.append(
                    "Note: DSLD records reflect declared product labeling and do not by themselves establish efficacy or safety."
                )
                passages.append(
                    RetrievedPassage(
                        citation_id=build_citation_id(self.source_id, identifier),
                        source_id=self.source_id,
                        source=self.source_name,
                        source_kind=self.source_kind,
                        title=f"NIH ODS/DSLD Record: {product_name}",
                        identifier=identifier,
                        published_date=str(source_obj.get("entryDate") or now.strftime("%Y-%m-%d"))[:10],
                        excerpt=truncate_excerpt(" ".join(excerpt_parts)),
                        study_type="Authoritative supplement registry",
                        evidence_grade="low",
                        url=f"https://dsld.od.nih.gov/label/{dsld_id}",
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
