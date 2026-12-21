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
from app.schemas.common import Category, EvidenceGrade


def _grade_from_pubtypes(pubtypes: list[str]) -> tuple[str, EvidenceGrade]:
    lowered = {p.lower() for p in pubtypes}
    if any("meta-analysis" in p or "systematic review" in p for p in lowered):
        return "Systematic review / meta-analysis", "high"
    if any("randomized controlled trial" in p for p in lowered):
        return "Randomized controlled trial", "moderate"
    if any("clinical trial" in p for p in lowered):
        return "Clinical trial", "moderate"
    if any("review" in p for p in lowered):
        return "Peer-reviewed review", "low"
    if any("case reports" in p for p in lowered):
        return "Case report", "very_low"
    return "Peer-reviewed publication", "low"


class PubMedConnector:
    """NCBI PubMed E-utilities connector for peer-reviewed scientific publications."""

    source_id = "pubmed"
    source_name = "PubMed (NCBI)"
    source_kind: SourceKind = "scientific_research"
    supported_categories: frozenset[Category] = frozenset(
        {"cosmetics", "food", "medicines", "supplements", "other"}
    )
    base_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"

    def __init__(self, api_key: str | None = None) -> None:
        self._api_key = api_key

    async def fetch(self, query: SourceQuery, client: httpx.AsyncClient) -> SourceFetchResult:
        # Build targeted search combining canonical name/synonym with safety/review context
        term = query.name
        search_query = f'"{term}"[Title/Abstract] AND (safety[Title/Abstract] OR toxicity[Title/Abstract] OR review[Publication Type])'
        esearch_params: dict[str, str | int] = {
            "db": "pubmed",
            "term": search_query,
            "retmode": "json",
            "retmax": query.max_results,
            "sort": "relevance",
        }
        if self._api_key:
            esearch_params["api_key"] = self._api_key

        try:
            s_resp = await client.get(f"{self.base_url}/esearch.fcgi", params=esearch_params)
            s_resp.raise_for_status()
            id_list = s_resp.json().get("esearchresult", {}).get("idlist") or []
        except httpx.HTTPError as exc:
            return SourceFetchResult(
                source_id=self.source_id,
                source_name=self.source_name,
                source_kind=self.source_kind,
                status="unavailable",
                error=f"{exc.__class__.__name__}: {str(exc)[:120]}",
            )
        except ValueError as exc:
            return SourceFetchResult(
                source_id=self.source_id,
                source_name=self.source_name,
                source_kind=self.source_kind,
                status="unavailable",
                error=f"InvalidJSON: {str(exc)[:80]}",
            )

        if not id_list:
            return SourceFetchResult(
                source_id=self.source_id,
                source_name=self.source_name,
                source_kind=self.source_kind,
                status="empty",
            )

        esummary_params: dict[str, str] = {
            "db": "pubmed",
            "id": ",".join(str(pid) for pid in id_list[: query.max_results]),
            "retmode": "json",
        }
        if self._api_key:
            esummary_params["api_key"] = self._api_key

        try:
            sum_resp = await client.get(f"{self.base_url}/esummary.fcgi", params=esummary_params)
            sum_resp.raise_for_status()
            summary_result = sum_resp.json().get("result") or {}
        except (httpx.HTTPError, ValueError) as exc:
            return SourceFetchResult(
                source_id=self.source_id,
                source_name=self.source_name,
                source_kind=self.source_kind,
                status="unavailable",
                error=f"{exc.__class__.__name__}: {str(exc)[:120]}",
            )

        passages: list[RetrievedPassage] = []
        now = utcnow()
        for pmid in id_list[: query.max_results]:
            record = summary_result.get(str(pmid))
            if not isinstance(record, dict):
                continue
            title = str(record.get("title") or f"PubMed article {pmid}").rstrip(".")
            journal = str(record.get("fulljournalname") or record.get("source") or "Peer-reviewed journal")
            pubdate = str(record.get("pubdate") or now.strftime("%Y-%m-%d"))[:32]
            pubtypes = [str(p) for p in (record.get("pubtype") or [])]
            study_type, evidence_grade = _grade_from_pubtypes(pubtypes)
            identifier = f"PMID:{pmid}"
            excerpt = truncate_excerpt(
                f"{title}. Published in {journal} ({pubdate}). Study type: {study_type}. "
                f"Retrieved from PubMed ({identifier}); consult full abstract/article before drawing clinical conclusions."
            )
            passages.append(
                RetrievedPassage(
                    citation_id=build_citation_id(self.source_id, identifier),
                    source_id=self.source_id,
                    source=self.source_name,
                    source_kind=self.source_kind,
                    title=title,
                    identifier=identifier,
                    published_date=pubdate,
                    excerpt=excerpt,
                    study_type=study_type,
                    evidence_grade=evidence_grade,
                    url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                    retrieved_at=now,
                    ingredient_id=query.canonical_id,
                    query_terms=[term],
                )
            )

        return SourceFetchResult(
            source_id=self.source_id,
            source_name=self.source_name,
            source_kind=self.source_kind,
            status="ok" if passages else "empty",
            passages=passages,
        )
