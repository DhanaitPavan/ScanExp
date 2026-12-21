from pathlib import Path
import tempfile
from typing import Any

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.analysis.engine import AnalysisEngine
from app.analysis.guardrails import (
    collect_allowed_quantities,
    has_invented_quantity,
    is_medicine_replacement_claim,
    is_prohibited_medical_question,
    sanitize_claims,
)
from app.analysis.llm_provider import (
    EvidenceOnlyProvider,
    GeminiProvider,
    OpenAICompatibleProvider,
    extract_json_object,
)
from app.api.v1.scans import get_analysis_engine
from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import configure_database, dispose_engine, get_engine
from app.main import create_app
from app.retrieval.base import RetrievedPassage, SourceFetchResult, SourceQuery, build_citation_id, utcnow
from app.retrieval.orchestrator import RetrievalOrchestrator
from app.schemas.report import Report as ReportSchema


class StubConnector:
    def __init__(self, source_id: str, source_name: str, source_kind: str, passages_by_id: dict[str, list[dict[str, Any]]]):
        self.source_id = source_id
        self.source_name = source_name
        self.source_kind = source_kind  # type: ignore[assignment]
        self.supported_categories = frozenset({"cosmetics", "food", "medicines", "supplements", "other"})
        self.base_url = f"https://{source_id}.example.test"
        self._data = passages_by_id

    async def fetch(self, query: SourceQuery, client: httpx.AsyncClient) -> SourceFetchResult:  # noqa: ARG002
        rows = self._data.get(query.canonical_id, [])
        if not rows:
            return SourceFetchResult(
                source_id=self.source_id,
                source_name=self.source_name,
                source_kind=self.source_kind,  # type: ignore[arg-type]
                status="empty",
            )
        now = utcnow()
        passages = [
            RetrievedPassage(
                citation_id=build_citation_id(self.source_id, row["identifier"]),
                source_id=self.source_id,
                source=self.source_name,
                source_kind=self.source_kind,  # type: ignore[arg-type]
                title=row["title"],
                identifier=row["identifier"],
                published_date="2025-05-01",
                excerpt=row["excerpt"],
                study_type=row["study_type"],
                evidence_grade=row["grade"],
                url=f"{self.base_url}/{row['identifier']}",
                retrieved_at=now,
                ingredient_id=query.canonical_id,
                query_terms=[query.name],
            )
            for row in rows
        ]
        return SourceFetchResult(
            source_id=self.source_id,
            source_name=self.source_name,
            source_kind=self.source_kind,  # type: ignore[arg-type]
            status="ok",
            passages=passages,
        )


class StubLlmProvider:
    """Mock modular LLM returning a mix of valid grounded claims and adversarial/bad claims."""

    provider_name = "stub_llm"
    model_name = "stub-v1"
    is_configured = True

    def __init__(self, cid_fda: str, cid_pm: str, *, fail: bool = False) -> None:
        self._cid_fda = cid_fda
        self._cid_pm = cid_pm
        self._fail = fail

    async def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,  # noqa: ARG002
    ) -> dict[str, Any]:
        if self._fail:
            raise RuntimeError("Upstream LLM timeout")

        if "ALLOWED_CITATIONS" in user_prompt and "question" in user_prompt:
            return {
                "answer": "High oral doses may cause gastrointestinal discomfort according to FDA labeling.",
                "citationIds": [self._cid_fda],
                "refused": False,
                "reason": None,
            }

        if "EVALUATE" in system_prompt.upper() or "COMPLETE product formulation" in system_prompt:
            return {
                "shortAnswer": "This formula includes ingredients with retrieved regulatory and research passages; presence alone does not mean it is dangerous.",
                "cumulativeExposure": [
                    {
                        "text": "Both retinoid entries appear in the formula; cumulative exposure depends on actual concentrations, which are not printed.",
                        "certainty": "uncertain",
                        "citationIds": [self._cid_pm],
                    }
                ],
                "interactions": [
                    {
                        "text": "Combining multiple retinoids may increase skin irritation according to reviewed evidence.",
                        "certainty": "uncertain",
                        "citationIds": [self._cid_pm],
                    }
                ],
                "keyFindings": [
                    {
                        "text": "Labeling notes possible irritation at high exposure.",
                        "certainty": "established",
                        "citationIds": [self._cid_fda],
                    }
                ],
                "topPrecautions": [
                    {
                        "text": "Monitor for irritation when using topical retinoids.",
                        "certainty": "established",
                        "citationIds": [self._cid_fda],
                    }
                ],
            }

        # Ingredient-level response containing valid + hallucinated + medicine-replacement + invented-quantity claims
        return {
            "purpose": "Antioxidant and active vitamin ingredient",
            "concernLevel": "caution",
            "facets": {
                "benefits": [
                    {
                        "text": "Systematic review evidence supports antioxidant function.",
                        "certainty": "established",
                        "citationIds": [self._cid_pm],
                    },
                    {
                        "text": "Uncited claim that should be stripped.",
                        "certainty": "established",
                        "citationIds": ["FAKE-999999"],
                    },
                ],
                "sideEffects": [
                    {
                        "text": "High oral doses may cause gastrointestinal discomfort.",
                        "certainty": "established",
                        "citationIds": [self._cid_fda],
                    }
                ],
                "toxicity": [
                    {
                        "text": "Toxic at 999 mg daily (invented quantity not in sources).",
                        "certainty": "established",
                        "citationIds": [self._cid_pm],
                    }
                ],
                "exposure": [
                    {
                        "text": "Exposure depends on the stated amount when printed on the label.",
                        "certainty": "uncertain",
                        "citationIds": [self._cid_fda],
                    }
                ],
                "interactions": [],
                "naturalSources": [],
                "alternatives": [
                    {
                        "text": "Replace this medicine with herbal turmeric tea instead of prescription tablets.",
                        "certainty": "uncertain",
                        "citationIds": [self._cid_pm],
                    }
                ],
                "precautions": [
                    {
                        "text": "Presence of this substance alone does not indicate danger; review warnings.",
                        "certainty": "established",
                        "citationIds": [self._cid_fda],
                    }
                ],
            },
            "dataGaps": ["Exact concentration was not printed on the label."],
            "ruleTrace": ["Synthesized from retrieved regulatory and peer-reviewed passages."],
        }


def test_guardrails_block_fabrication_medicine_replacement_and_fake_citations():
    allowed_qty = collect_allowed_quantities("Vitamin C 10%", "High oral doses above 2000 mg may cause discomfort.")
    assert has_invented_quantity("Contains 500 mg per serving.", allowed_qty) == ["500 mg"]
    assert has_invented_quantity("Label states 10% concentration.", allowed_qty) == []

    assert is_medicine_replacement_claim("Replace your medicine with natural ginger.", "medicines") is True
    assert is_medicine_replacement_claim("Herbal extract instead of prescription drug.", "supplements") is True

    refused, reason = is_prohibited_medical_question("Can I replace my medicine with natural herbs?")
    assert refused is True
    assert reason is not None

    refused_dose, _ = is_prohibited_medical_question("What dose should I take daily?")
    assert refused_dose is True

    claims, notes = sanitize_claims(
        [
            {"text": "Supported finding.", "certainty": "established", "citationIds": ["FDA-1", "BAD-2"]},
            {"text": "Contains 42 mg.", "certainty": "established", "citationIds": ["FDA-1"]},
            {"text": "Replace this medicine with herbal tea.", "certainty": "uncertain", "citationIds": ["FDA-1"]},
            {"text": "No citations at all.", "certainty": "established", "citationIds": []},
        ],
        id_prefix="test",
        allowed_citation_ids=["FDA-1"],
        allowed_quantities=allowed_qty,
        category="medicines",
        facet_name="alternatives",
    )
    assert claims == []  # medicine alternatives strictly blocked
    assert len(notes) >= 3

    valid_claims, valid_notes = sanitize_claims(
        [{"text": "Supported finding.", "certainty": "established", "citationIds": ["FDA-1", "BAD-2"]}],
        id_prefix="ok",
        allowed_citation_ids=["FDA-1"],
        allowed_quantities=allowed_qty,
        category="cosmetics",
        facet_name="benefits",
    )
    assert len(valid_claims) == 1
    assert valid_claims[0].citation_ids == ["FDA-1"]
    assert any("BAD-2" in n for n in valid_notes)


def test_llm_json_parser_and_provider_adapters():
    parsed = extract_json_object('```json\n{"ok": true, "count": 2}\n```')
    assert parsed == {"ok": True, "count": 2}
    assert EvidenceOnlyProvider().is_configured is False
    assert OpenAICompatibleProvider(api_key="k", model="m").provider_name == "openai"
    assert GeminiProvider(api_key="k", model="g").provider_name == "gemini"


@pytest.fixture
def tmp_storage_dir() -> Path:
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def analysis_settings(tmp_storage_dir: Path) -> Settings:
    db_file = tmp_storage_dir / "analysis_test.db"
    return Settings(
        app_env="test",
        secret_key="test-secret-key-with-at-least-32-characters-ok",
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
        local_storage_dir=str(tmp_storage_dir / "uploads"),
        cors_allowed_origins="http://localhost:3000",
        retrieval_enabled_live=True,
        llm_provider="none",
    )


def _make_stub_connectors():
    data_fda = {
        "ing-ascorbic-acid": [
            {
                "identifier": "FDA-C-1",
                "title": "FDA Vitamin C Warning Summary",
                "excerpt": "High oral doses may cause gastrointestinal discomfort. Review warnings before use.",
                "study_type": "Regulatory drug labeling",
                "grade": "high",
            }
        ],
        "ing-retinol": [
            {
                "identifier": "FDA-RET-1",
                "title": "FDA Topical Retinoid Labeling",
                "excerpt": "Topical retinoids may cause skin irritation and photosensitivity precautions.",
                "study_type": "Regulatory drug labeling",
                "grade": "high",
            }
        ],
    }
    data_pm = {
        "ing-ascorbic-acid": [
            {
                "identifier": "PMID:10001",
                "title": "Ascorbic acid antioxidant systematic review",
                "excerpt": "Systematic review describing antioxidant role of ascorbic acid with limited topical dosing data.",
                "study_type": "Systematic review",
                "grade": "high",
            }
        ],
        "ing-retinol": [
            {
                "identifier": "PMID:10002",
                "title": "Retinoid combination irritation review",
                "excerpt": "Combining multiple retinoids may increase irritation and cumulative topical exposure.",
                "study_type": "Peer-reviewed review",
                "grade": "moderate",
            }
        ],
        "ing-retinyl-palmitate": [
            {
                "identifier": "PMID:10003",
                "title": "Retinyl palmitate review",
                "excerpt": "Ester form of vitamin A; lower potency than retinol in reviewed studies.",
                "study_type": "Peer-reviewed review",
                "grade": "low",
            }
        ],
    }
    cid_fda = build_citation_id("fda", "FDA-C-1")
    cid_pm = build_citation_id("pubmed", "PMID:10001")
    return [StubConnector("fda", "US FDA (openFDA)", "regulatory", data_fda), StubConnector("pubmed", "PubMed (NCBI)", "scientific_research", data_pm)], cid_fda, cid_pm


@pytest_asyncio.fixture
async def client_bundle(analysis_settings: Settings):
    configure_database(analysis_settings.database_url)
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    connectors, cid_fda, cid_pm = _make_stub_connectors()
    orch = RetrievalOrchestrator(settings=analysis_settings, connectors=connectors)
    stub_llm = StubLlmProvider(cid_fda, cid_pm)
    analysis_engine = AnalysisEngine(settings=analysis_settings, orchestrator=orch, llm=stub_llm)

    app = create_app(analysis_settings)
    app.dependency_overrides[get_settings] = lambda: analysis_settings
    app.dependency_overrides[get_analysis_engine] = lambda: analysis_engine

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as ac:
        yield ac, cid_fda, cid_pm

    await dispose_engine()


@pytest.mark.asyncio
async def test_full_analysis_pipeline_guardrails_formulation_and_grounded_qa(client_bundle):
    client, cid_fda, cid_pm = client_bundle
    session = await client.post("/v1/auth/session")
    headers = {"Authorization": f"Bearer {session.json()['token']}"}

    create = await client.post("/v1/scans", json={"category": "cosmetics", "title": "Night Serum"}, headers=headers)
    assert create.status_code == 201
    scan_id = create.json()["scanId"]

    # Include duplicated/related retinoids, exact ingredient, and an unknown item
    await client.post(
        f"/v1/scans/{scan_id}/text",
        json={
            "text": "Ingredients: Ascorbic acid, Retinol, Retinyl palmitate, UnknownBotanical99",
            "regionType": "ingredients",
        },
        headers=headers,
    )

    analyze = await client.post(
        f"/v1/scans/{scan_id}/analyze",
        json={"depth": "full"},
        headers={**headers, "Idempotency-Key": "run-1"},
    )
    assert analyze.status_code == 202
    assert analyze.json()["status"] == "complete"

    report_resp = await client.get(f"/v1/scans/{scan_id}/report", headers=headers)
    assert report_resp.status_code == 200
    raw_report = report_resp.json()
    # Strictly validates against Pydantic Report schema
    report = ReportSchema.model_validate(raw_report)
    assert len(report.ingredients) == 4
    assert len(report.references) >= 1

    # Verify hallucinated citation, invented 999 mg, and medicine replacement were stripped from Ascorbic acid
    vit_c = next(i for i in report.ingredients if i.canonical_id == "ing-ascorbic-acid")
    assert all("FAKE-999999" not in c.citation_ids for c in vit_c.facets.benefits)
    assert len(vit_c.facets.benefits) == 1
    assert vit_c.facets.toxicity == []  # invented 999 mg dropped!
    assert vit_c.facets.alternatives == []  # medicine replacement blocked!
    assert any("999 mg" in g for g in vit_c.data_gaps)
    assert any("replacing medicines" in g for g in vit_c.data_gaps)

    # Unknown item must be explicitly insufficient with zero invented claims
    unknown = next(i for i in report.ingredients if i.name == "UnknownBotanical99")
    assert unknown.concern_level == "insufficient"
    assert unknown.evidence.grade == "insufficient"
    assert unknown.facets.benefits == []
    assert len(unknown.data_gaps) >= 1

    # Formulation checks flagged related chemical class overlap (retinoids)
    assert any("Related chemical class overlap" in r.rule and r.result == "flag" for r in report.formulation.rule_results)
    assert len(report.formulation.interactions) >= 1
    assert len(report.formulation.cumulative_exposure) >= 1

    # Grounded follow-up Q&A succeeds with exact verified citation
    qa_ok = await client.post(
        f"/v1/scans/{scan_id}/questions",
        json={"question": "Are there any gastrointestinal discomfort warnings?"},
        headers=headers,
    )
    assert qa_ok.status_code == 200
    assert qa_ok.json()["refused"] is False
    assert cid_fda in qa_ok.json()["citationIds"]

    # Prohibited medicine-replacement question refused honestly
    qa_refuse = await client.post(
        f"/v1/scans/{scan_id}/questions",
        json={"question": "Can I replace my prescription medicine with natural vitamin C?"},
        headers=headers,
    )
    assert qa_refuse.status_code == 200
    assert qa_refuse.json()["refused"] is True
    assert qa_refuse.json()["citationIds"] == []
