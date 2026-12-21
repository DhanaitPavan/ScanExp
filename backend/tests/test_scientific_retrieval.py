from pathlib import Path
import tempfile

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.api.v1.retrieval import get_retrieval_orchestrator
from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import configure_database, dispose_engine, get_engine
from app.main import create_app
from app.retrieval.base import SourceQuery
from app.retrieval.orchestrator import RetrievalOrchestrator
from app.retrieval.rag import RagContextBuilder
from app.retrieval.sources import (
    DailyMedConnector,
    EfsaConnector,
    FssaiConnector,
    NihOdsConnector,
    OpenFdaConnector,
    PubChemConnector,
    PubMedConnector,
)


def _mock_handler(request: httpx.Request) -> httpx.Response:
    url = str(request.url)

    # PubChem
    if "pubchem.ncbi.nlm.nih.gov" in url:
        return httpx.Response(
            200,
            json={
                "PropertyTable": {
                    "Properties": [
                        {
                            "CID": 54670067,
                            "Title": "Ascorbic Acid",
                            "MolecularFormula": "C6H8O6",
                            "MolecularWeight": "176.12",
                            "IUPACName": "(2R)-2-[(1S)-1,2-dihydroxyethyl]-3,4-dihydroxy-2H-furan-5-one",
                        }
                    ]
                }
            },
        )

    # NIH ODS / DSLD
    if "api.ods.od.nih.gov" in url:
        return httpx.Response(
            200,
            json={
                "hits": [
                    {
                        "_id": "12345",
                        "_source": {
                            "id": "12345",
                            "fullName": "Vitamin C 500 mg Tablet",
                            "brandName": "ExampleLab",
                            "entryDate": "2025-11-01",
                            "productType": "Vitamin",
                        },
                    }
                ]
            },
        )

    # DailyMed
    if "dailymed.nlm.nih.gov" in url:
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "setid": "abc-123-def",
                        "title": "ASCORBIC ACID INJECTION",
                        "published_date": "2025-08-15",
                    }
                ]
            },
        )

    # openFDA (simulate 503 unavailable on purpose to test resilience in some calls, or return label)
    if "api.fda.gov" in url:
        if "FAIL_UNII" in url:
            return httpx.Response(503, text="Service temporarily unavailable")
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "set_id": "fda-set-001",
                        "effective_time": "20250910",
                        "openfda": {"brand_name": ["Ascorbic Acid USP"]},
                        "warnings": ["For informational reference: high oral doses may cause GI discomfort."],
                    }
                ]
            },
        )

    # EFSA OpenFoodTox
    if "openapi.efsa.europa.eu" in url:
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "id": "EFSA-Q-2020-001",
                        "name": "Ascorbic acid (E300)",
                        "referenceValue": "ADI not specified",
                        "publishedDate": "2024-06-20",
                        "url": "https://www.efsa.europa.eu/en/efsajournal/pub/1234",
                    }
                ]
            },
        )

    # FSSAI mock mirror
    if "fssai-mock.local" in url:
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "insCode": "INS 300",
                        "name": "Ascorbic Acid",
                        "maxLevel": "GMP",
                        "effectiveDate": "2025-01-01",
                        "url": "https://www.fssai.gov.in/cms/food-safety-and-standards-regulations.php",
                    }
                ]
            },
        )

    # PubMed esearch + esummary
    if "eutils.ncbi.nlm.nih.gov" in url and "esearch.fcgi" in url:
        return httpx.Response(200, json={"esearchresult": {"idlist": ["38001234"]}})
    if "eutils.ncbi.nlm.nih.gov" in url and "esummary.fcgi" in url:
        return httpx.Response(
            200,
            json={
                "result": {
                    "38001234": {
                        "title": "Systematic review of dietary ascorbic acid safety.",
                        "fulljournalname": "Journal of Nutrition Science",
                        "pubdate": "2024 May",
                        "pubtype": ["Systematic Review", "Journal Article"],
                    }
                }
            },
        )

    return httpx.Response(404)


def _failing_handler(_request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("upstream unreachable")


@pytest.fixture
def tmp_storage_dir() -> Path:
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def retrieval_settings(tmp_storage_dir: Path) -> Settings:
    db_file = tmp_storage_dir / "retrieval_test.db"
    return Settings(
        app_env="test",
        secret_key="test-secret-key-with-at-least-32-characters-ok",
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
        local_storage_dir=str(tmp_storage_dir / "uploads"),
        cors_allowed_origins="http://localhost:3000",
        retrieval_enabled_live=True,
        retrieval_cache_ttl_hours=24,
    )


@pytest_asyncio.fixture
async def client_and_orch(retrieval_settings: Settings):
    configure_database(retrieval_settings.database_url)
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    mock_http = httpx.AsyncClient(transport=httpx.MockTransport(_mock_handler))
    connectors = [
        PubChemConnector(),
        NihOdsConnector(),
        DailyMedConnector(),
        OpenFdaConnector(),
        EfsaConnector(),
        FssaiConnector(base_url="https://fssai-mock.local"),
        PubMedConnector(),
    ]
    orchestrator = RetrievalOrchestrator(
        settings=retrieval_settings,
        connectors=connectors,
        http_client=mock_http,
    )

    app = create_app(retrieval_settings)
    app.dependency_overrides[get_settings] = lambda: retrieval_settings
    app.dependency_overrides[get_retrieval_orchestrator] = lambda: orchestrator

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as ac:
        yield ac, orchestrator

    await mock_http.aclose()
    await dispose_engine()


@pytest.mark.asyncio
async def test_all_seven_connectors_retrieve_with_urls_dates_and_grades():
    query = SourceQuery(
        canonical_id="ing-ascorbic-acid",
        name="Ascorbic acid",
        synonyms=("Vitamin C", "L-ascorbic acid", "E300"),
        identifiers={"inci": "ASCORBIC ACID", "cas": "50-81-7", "eNumber": "E300", "unii": "PQ6CK8PD0R"},
        category="supplements",
        max_results=2,
    )
    connectors = [
        PubChemConnector(),
        NihOdsConnector(),
        DailyMedConnector(),
        OpenFdaConnector(),
        EfsaConnector(),
        FssaiConnector(base_url="https://fssai-mock.local"),
        PubMedConnector(),
    ]
    async with httpx.AsyncClient(transport=httpx.MockTransport(_mock_handler)) as http:
        results = [await c.fetch(query, http) for c in connectors]

    by_id = {r.source_id: r for r in results}
    assert set(by_id.keys()) == {"pubchem", "nih_ods", "dailymed", "fda", "efsa", "fssai", "pubmed"}
    for sid, res in by_id.items():
        assert res.status == "ok", f"{sid} should succeed, got {res.status} ({res.error})"
        assert len(res.passages) >= 1
        p = res.passages[0]
        assert p.url and p.url.startswith("https://")
        assert p.retrieved_at is not None
        assert p.evidence_grade in {"high", "moderate", "low", "very_low"}

    # Verify regulatory vs scientific research distinction
    assert by_id["fda"].source_kind == "regulatory"
    assert by_id["dailymed"].source_kind == "regulatory"
    assert by_id["efsa"].source_kind == "regulatory"
    assert by_id["fssai"].source_kind == "regulatory"
    assert by_id["pubmed"].source_kind == "scientific_research"
    assert by_id["nih_ods"].source_kind == "authoritative_monograph"
    assert by_id["pubchem"].source_kind == "chemical_database"
    assert by_id["pubmed"].passages[0].evidence_grade == "high"  # systematic review


@pytest.mark.asyncio
async def test_unavailable_sources_handled_without_fabricating_evidence(retrieval_settings: Settings):
    configure_database(retrieval_settings.database_url)
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with httpx.AsyncClient(transport=httpx.MockTransport(_failing_handler)) as failing_http:
        orch = RetrievalOrchestrator(
            settings=retrieval_settings,
            connectors=[PubChemConnector(), OpenFdaConnector(), PubMedConnector(), FssaiConnector()],
            http_client=failing_http,
        )
        from app.db.session import get_session_factory
        async with get_session_factory()() as db:
            bundle = await orch.retrieve_for_ingredient(
                db,
                SourceQuery(canonical_id="ing-caffeine", name="Caffeine", category="supplements"),
            )
            assert bundle.all_passages == []
            assert all(s.status == "unavailable" for s in bundle.source_statuses)
            assert any("Unavailable sources" in gap for gap in bundle.data_gaps)

            rag = RagContextBuilder().build_context(bundle.all_passages, query_text="safety")
            assert rag.allowed_citation_ids == []
            assert "NO_RETRIEVED_EVIDENCE" in rag.context_text

    await dispose_engine()


@pytest.mark.asyncio
async def test_api_retrieval_cache_rag_context_and_citation_validation(client_and_orch):
    client, _ = client_and_orch

    # List all 7 modular sources
    sources = await client.get("/v1/retrieval/sources")
    assert sources.status_code == 200
    ids = {item["sourceId"] for item in sources.json()["items"]}
    assert ids == {"pubchem", "nih_ods", "dailymed", "fda", "efsa", "fssai", "pubmed"}

    # First call fetches live and caches in DB
    first = await client.post(
        "/v1/retrieval/ingredients/ing-ascorbic-acid",
        json={"category": "food", "queryText": "safety and regulatory limits"},
    )
    assert first.status_code == 200
    body1 = first.json()
    assert body1["cacheHit"] is False
    assert len(body1["regulatory"]) >= 3  # FDA, EFSA, FSSAI (DailyMed not in food category)
    assert len(body1["scientificResearch"]) >= 2  # PubMed + NIH ODS
    assert len(body1["chemicalDatabase"]) == 1  # PubChem
    assert body1["ragContext"]["allowedCitationIds"]
    assert "[REGULATORY]" in body1["ragContext"]["contextText"]
    assert "[SCIENTIFIC RESEARCH]" in body1["ragContext"]["contextText"]

    # Validate citation checking strips hallucinated IDs
    allowed = body1["ragContext"]["allowedCitationIds"]
    valid, invalid = RagContextBuilder.validate_citations([allowed[0], "FAKE-999999"], allowed)
    assert valid == [allowed[0]]
    assert invalid == ["FAKE-999999"]

    # Second call serves from DB cache without hitting upstream
    second = await client.post(
        "/v1/retrieval/ingredients/ing-ascorbic-acid",
        json={"category": "food", "queryText": "safety"},
    )
    assert second.status_code == 200
    assert second.json()["cacheHit"] is True
    assert all(s["status"] == "cached" for s in second.json()["sourceStatuses"])

    # Cached reference is directly readable with sourceKind and retrievedAt
    ref_id = allowed[0]
    ref_resp = await client.get(f"/v1/references/{ref_id}")
    assert ref_resp.status_code == 200
    assert ref_resp.json()["sourceKind"] in {
        "regulatory",
        "scientific_research",
        "chemical_database",
        "authoritative_monograph",
    }
    assert ref_resp.json()["retrievedAt"] is not None

    # Full scan retrieval workflow using confirmed resolved ingredients
    session = await client.post("/v1/auth/session")
    headers = {"Authorization": f"Bearer {session.json()['token']}"}
    scan = await client.post("/v1/scans", json={"category": "supplements"}, headers=headers)
    scan_id = scan.json()["scanId"]
    await client.post(
        f"/v1/scans/{scan_id}/text",
        json={"text": "Ingredients: Ascorbic acid", "regionType": "ingredients"},
        headers=headers,
    )
    scan_ret = await client.post(
        f"/v1/retrieval/scans/{scan_id}",
        json={"queryText": "upper intake limit"},
        headers=headers,
    )
    assert scan_ret.status_code == 200
    s_body = scan_ret.json()
    assert s_body["totalReferences"] >= 1
    assert s_body["regulatoryCount"] >= 1
    assert s_body["scientificCount"] >= 1
