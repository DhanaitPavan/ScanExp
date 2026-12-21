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


class PubChemConnector:
    """PubChem PUG REST API connector (chemical identity, formula, synonyms, CID links)."""

    source_id = "pubchem"
    source_name = "PubChem (NCBI)"
    source_kind: SourceKind = "chemical_database"
    supported_categories: frozenset[Category] = frozenset(
        {"cosmetics", "food", "medicines", "supplements", "other"}
    )
    base_url = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"

    async def fetch(self, query: SourceQuery, client: httpx.AsyncClient) -> SourceFetchResult:
        # Prefer CAS number when available for exact chemical identity, then canonical name & synonyms.
        terms: list[str] = []
        if query.identifiers.get("cas"):
            terms.append(query.identifiers["cas"])
        terms.extend(query.search_terms(limit=3))

        last_error: str | None = None
        for term in terms:
            url = (
                f"{self.base_url}/compound/name/{quote(term, safe='')}"
                "/property/Title,MolecularFormula,MolecularWeight,IUPACName/JSON"
            )
            try:
                resp = await client.get(url)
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

            props_list = payload.get("PropertyTable", {}).get("Properties") or []
            if not props_list:
                continue

            passages: list[RetrievedPassage] = []
            now = utcnow()
            for props in props_list[: query.max_results]:
                cid = props.get("CID")
                if not cid:
                    continue
                title = str(props.get("Title") or query.name)
                formula = props.get("MolecularFormula") or "not listed"
                weight = props.get("MolecularWeight") or "not listed"
                iupac = props.get("IUPACName") or "not listed"
                identifier = f"CID:{cid}"
                excerpt = truncate_excerpt(
                    f"PubChem compound record {identifier} for '{title}'. "
                    f"Molecular formula: {formula}. Molecular weight: {weight} g/mol. "
                    f"IUPAC name: {iupac}. Matched query term: '{term}'."
                )
                passages.append(
                    RetrievedPassage(
                        citation_id=build_citation_id(self.source_id, identifier),
                        source_id=self.source_id,
                        source=self.source_name,
                        source_kind=self.source_kind,
                        title=f"PubChem Compound Summary: {title}",
                        identifier=identifier,
                        published_date=now.strftime("%Y-%m-%d"),
                        excerpt=excerpt,
                        study_type="Chemical database record",
                        evidence_grade="high",
                        url=f"https://pubchem.ncbi.nlm.nih.gov/compound/{cid}",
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
