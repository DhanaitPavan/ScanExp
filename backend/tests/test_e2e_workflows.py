import hashlib
import io
from pathlib import Path
import tempfile
from typing import Any

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.exc import OperationalError

from app.analysis.engine import AnalysisEngine
from app.api.deps import get_current_user
from app.api.v1.retrieval import get_retrieval_orchestrator
from app.api.v1.scans import get_analysis_engine
from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import configure_database, dispose_engine, get_db, get_engine
from app.main import create_app
from app.retrieval.base import RetrievedPassage, SourceFetchResult, SourceQuery, build_citation_id, utcnow
from app.retrieval.orchestrator import RetrievalOrchestrator
from app.schemas.report import Report as ReportSchema


def _make_label_bytes(lines: list[str], *, fmt: str = "JPEG") -> bytes:
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (1100, 420), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()
    for p in (r"C:\Windows\Fonts\arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if Path(p).is_file():
            font = ImageFont.truetype(p, size=34)
            break
    y = 45
    for line in lines:
        draw.text((36, y), line, fill=(10, 10, 10), font=font)
        y += 62
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


class _StubSource:
    def __init__(self, source_id: str, name: str, kind: str, data: dict[str, list[dict[str, Any]]], *, fail: bool = False):
        self.source_id = source_id
        self.source_name = name
        self.source_kind = kind  # type: ignore[assignment]
        self.supported_categories = frozenset({"cosmetics", "food", "medicines", "supplements", "other"})
        self.base_url = f"https://{source_id}.test"
        self._data = data
        self._fail = fail

    async def fetch(self, query: SourceQuery, client: httpx.AsyncClient) -> SourceFetchResult:  # noqa: ARG002
        if self._fail:
            return SourceFetchResult(
                source_id=self.source_id,
                source_name=self.source_name,
                source_kind=self.source_kind,  # type: ignore[arg-type]
                status="unavailable",
                error="Simulated upstream 503",
            )
        rows = self._data.get(query.canonical_id, [])
        if not rows:
            return SourceFetchResult(
                source_id=self.source_id,
                source_name=self.source_name,
                source_kind=self.source_kind,  # type: ignore[arg-type]
                status="empty",
            )
        now = utcnow()
        return SourceFetchResult(
            source_id=self.source_id,
            source_name=self.source_name,
            source_kind=self.source_kind,  # type: ignore[arg-type]
            status="ok",
            passages=[
                RetrievedPassage(
                    citation_id=build_citation_id(self.source_id, r["id"]),
                    source_id=self.source_id,
                    source=self.source_name,
                    source_kind=self.source_kind,  # type: ignore[arg-type]
                    title=r["title"],
                    identifier=r["id"],
                    published_date="2025-06-01",
                    excerpt=r["excerpt"],
                    study_type=r["study_type"],
                    evidence_grade=r["grade"],
                    url=f"{self.base_url}/{r['id']}",
                    retrieved_at=now,
                    ingredient_id=query.canonical_id,
                )
                for r in rows
            ],
        )


class _FailingLlm:
    provider_name = "failing_llm"
    model_name = "broken-v1"
    is_configured = True

    async def generate_json(self, **_kwargs) -> dict[str, Any]:
        raise RuntimeError("Simulated LLM 500 error")


@pytest.fixture
def tmp_dir() -> Path:
    with tempfile.TemporaryDirectory() as d:
        yield Path(d)


@pytest.fixture
def e2e_settings(tmp_dir: Path) -> Settings:
    return Settings(
        app_env="test",
        secret_key="test-secret-key-with-at-least-32-characters-ok",
        database_url=f"sqlite+aiosqlite:///{(tmp_dir / 'e2e.db').as_posix()}",
        local_storage_dir=str(tmp_dir / "uploads"),
        cors_allowed_origins="http://localhost:3000",
        max_upload_bytes=1024 * 1024,
        max_upload_images_per_scan=6,
        ocr_provider="auto",
        retrieval_enabled_live=True,
    )


@pytest_asyncio.fixture
async def env(e2e_settings: Settings, tmp_dir: Path):
    configure_database(e2e_settings.database_url)
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    fda_data = {
        "ing-salicylic-acid": [
            {
                "id": "FDA-SA-1",
                "title": "FDA OTC Salicylic Acid Monograph",
                "excerpt": "For external use only. Skin irritation and dryness warnings apply.",
                "study_type": "Regulatory monograph",
                "grade": "high",
            }
        ]
    }
    pm_data = {
        "ing-glycerin": [
            {
                "id": "PMID:20001",
                "title": "Glycerin skin barrier review",
                "excerpt": "Systematic review notes humectant hydration support with low irritation potential.",
                "study_type": "Systematic review",
                "grade": "high",
            }
        ]
    }
    orch = RetrievalOrchestrator(
        settings=e2e_settings,
        connectors=[
            _StubSource("fda", "US FDA (openFDA)", "regulatory", fda_data),
            _StubSource("pubmed", "PubMed (NCBI)", "scientific_research", pm_data),
        ],
    )
    analysis = AnalysisEngine(settings=e2e_settings, orchestrator=orch)

    app = create_app(e2e_settings)
    app.dependency_overrides[get_settings] = lambda: e2e_settings
    app.dependency_overrides[get_retrieval_orchestrator] = lambda: orch
    app.dependency_overrides[get_analysis_engine] = lambda: analysis

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as ac:
        yield ac, app, e2e_settings, tmp_dir

    await dispose_engine()


@pytest.mark.asyncio
async def test_full_cookie_e2e_workflow_camera_ocr_edit_identify_retrieve_analyze_history_delete(env):
    client, _app, _settings, tmp_dir = env

    # 1. Establish HttpOnly cookie session (matches browser credentials: 'include' + EventSource + img)
    s_resp = await client.post("/v1/auth/session")
    assert s_resp.status_code == 201
    assert "scanexp_session" in s_resp.cookies

    # 2. Create scan (auto-detect category)
    create = await client.post("/v1/scans", json={"locale": "en"})
    assert create.status_code == 201
    scan_id = create.json()["scanId"]

    # 3. Upload simulated camera JPEG image
    jpeg = _make_label_bytes(["Ingredients: Aqua, Glycerin, BHA, UnknownLab99"], fmt="JPEG")
    reg = await client.post(
        f"/v1/scans/{scan_id}/images",
        json=[{"filename": f"label-{i}.jpg", "contentType": "image/jpeg", "size": len(jpeg), "sha256": hashlib.sha256(jpeg).hexdigest()} for i in range(1)]
        if False
        else {
            "images": [
                {
                    "filename": "label-camera.jpg",
                    "contentType": "image/jpeg",
                    "size": len(jpeg),
                    "sha256": hashlib.sha256(jpeg).hexdigest(),
                }
            ]
        },
    )
    assert reg.status_code == 201
    target = reg.json()["images"][0]
    upload_path = target["uploadUrl"].replace("http://testserver", "")
    assert (await client.put(upload_path, content=jpeg)).status_code == 200
    assert (await client.post(f"/v1/scans/{scan_id}/images/{target['imageId']}/complete")).status_code == 200

    # 4. Run OCR extraction & verify private EXIF-stripped preview works via HttpOnly cookie
    ocr = await client.post(f"/v1/scans/{scan_id}/ocr")
    assert ocr.status_code == 200
    prev = await client.get(f"/v1/scans/{scan_id}/images/{target['imageId']}/preview")
    assert prev.status_code == 200
    assert "private" in prev.headers["cache-control"]
    assert prev.headers["x-content-type-options"] == "nosniff"

    # 5. User text correction (simulate correcting OCR text on Review screen)
    scan_state = (await client.get(f"/v1/scans/{scan_id}")).json()
    if scan_state["regions"]:
        region_id = scan_state["regions"][0]["id"]
        edited = await client.patch(
            f"/v1/scans/{scan_id}/regions/{region_id}",
            json={"text": "Ingredients: Aqua, Glycerin, BHA, UnknownLab99"},
        )
        assert edited.status_code == 200
    else:
        added = await client.post(
            f"/v1/scans/{scan_id}/text",
            json={"text": "Ingredients: Aqua, Glycerin, BHA, UnknownLab99", "regionType": "ingredients"},
        )
        assert added.status_code == 201

    # 6. Identify & confirm ambiguous BHA -> salicylic acid + unknown item -> unknown
    ident = await client.post(f"/v1/scans/{scan_id}/identify")
    assert ident.status_code == 200
    ident_body = ident.json()
    assert ident_body["category"] == "cosmetics"  # auto-detected from Aqua!
    bha = next(i for i in ident_body["items"] if i["rawText"] == "BHA")
    unk = next(i for i in ident_body["items"] if i["rawText"] == "UnknownLab99")
    assert bha["status"] == "uncertain"
    assert unk["status"] == "unresolved"

    confirm = await client.put(
        f"/v1/scans/{scan_id}/ingredients/confirmation",
        json={
            "items": [
                {"itemId": bha["itemId"], "canonicalId": "ing-salicylic-acid"},
                {"itemId": unk["itemId"], "status": "unknown"},
            ]
        },
    )
    assert confirm.status_code == 200

    # 7. Scientific retrieval step
    ret = await client.post(f"/v1/retrieval/scans/{scan_id}", json={"queryText": "irritation safety"})
    assert ret.status_code == 200
    assert ret.json()["totalReferences"] >= 2
    assert ret.json()["regulatoryCount"] >= 1
    assert ret.json()["scientificCount"] >= 1

    # 8. Individual + complete formulation analysis & final validated report
    analyze = await client.post(f"/v1/scans/{scan_id}/analyze", json={"depth": "full"})
    assert analyze.status_code == 202
    assert analyze.json()["status"] == "complete"

    report_resp = await client.get(f"/v1/scans/{scan_id}/report")
    assert report_resp.status_code == 200
    report = ReportSchema.model_validate(report_resp.json())
    assert len(report.ingredients) == 4
    sa = next(i for i in report.ingredients if i.canonical_id == "ing-salicylic-acid")
    assert sa.concern_level == "caution"
    unk_rep = next(i for i in report.ingredients if i.name == "UnknownLab99")
    assert unk_rep.concern_level == "insufficient"

    # 9. History, stats, export & cascade deletion (including stored image files)
    history = await client.get("/v1/me/scans")
    assert history.status_code == 200
    assert any(s["id"] == scan_id and s["status"] == "complete" for s in history.json()["items"])

    stats = await client.get("/v1/me/stats")
    assert stats.status_code == 200
    assert stats.json()["totalScans"] == 1

    export = await client.get("/v1/me/export")
    assert export.status_code == 200
    assert export.json()["scans"][0]["report"] is not None

    upload_files_before = list((tmp_dir / "uploads").rglob("*"))
    assert any(p.is_file() for p in upload_files_before)

    deleted = await client.delete(f"/v1/scans/{scan_id}")
    assert deleted.status_code == 204
    assert (await client.get(f"/v1/scans/{scan_id}")).status_code == 404
    upload_files_after = [p for p in (tmp_dir / "uploads").rglob("*") if p.is_file()]
    assert upload_files_after == []


@pytest.mark.asyncio
async def test_invalid_images_ocr_unavailable_missing_evidence_and_llm_failure(env):
    client, app, settings, _tmp_dir = env
    s = await client.post("/v1/auth/session")
    headers = {"Authorization": f"Bearer {s.json()['token']}"}
    scan_id = (await client.post("/v1/scans", json={"category": "food"}, headers=headers)).json()["scanId"]

    # Extension / MIME mismatch
    mismatch = await client.post(
        f"/v1/scans/{scan_id}/images",
        json={"images": [{"filename": "x.png", "contentType": "image/jpeg", "size": 50, "sha256": "a" * 64}]},
        headers=headers,
    )
    assert mismatch.status_code == 400

    # Tampered signature on PUT
    valid_png = _make_label_bytes(["Ingredients: Citric acid"], fmt="PNG")
    reg = await client.post(
        f"/v1/scans/{scan_id}/images",
        json={"images": [{"filename": "ok.png", "contentType": "image/png", "size": len(valid_png), "sha256": hashlib.sha256(valid_png).hexdigest()}]},
        headers=headers,
    )
    target = reg.json()["images"][0]
    bad_sig_url = target["uploadUrl"].replace("http://testserver", "").split("sig=")[0] + "sig=" + ("0" * 64)
    assert (await client.put(bad_sig_url, content=valid_png)).status_code == 403

    # Corrupt PNG bytes with valid PNG header & matching SHA-256
    corrupt_png = b"\x89PNG\r\n\x1a\n" + b"broken-data-123456"
    reg_c = await client.post(
        f"/v1/scans/{scan_id}/images",
        json={"images": [{"filename": "corrupt.png", "contentType": "image/png", "size": len(corrupt_png), "sha256": hashlib.sha256(corrupt_png).hexdigest()}]},
        headers=headers,
    )
    t_c = reg_c.json()["images"][0]
    put_c = t_c["uploadUrl"].replace("http://testserver", "")
    assert (await client.put(put_c, content=corrupt_png)).status_code == 200
    assert (await client.post(f"/v1/scans/{scan_id}/images/{t_c['imageId']}/complete", headers=headers)).status_code == 200

    # Simulate OCR engine unavailable
    no_ocr_settings = settings.model_copy(update={"ocr_provider": "none"})
    app.dependency_overrides[get_settings] = lambda: no_ocr_settings
    ocr_resp = await client.post(f"/v1/scans/{scan_id}/ocr", headers=headers)
    assert ocr_resp.status_code == 200
    assert ocr_resp.json()["engine"] == "unavailable"
    assert ocr_resp.json()["unreadableImages"] >= 1
    assert len(ocr_resp.json()["warnings"]) >= 1

    # Missing research evidence + failing LLM must degrade cleanly without errors or fabrication
    empty_orch = RetrievalOrchestrator(
        settings=settings,
        connectors=[_StubSource("fda", "US FDA", "regulatory", {}, fail=True)],
    )
    failing_engine = AnalysisEngine(settings=settings, orchestrator=empty_orch, llm=_FailingLlm())
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_analysis_engine] = lambda: failing_engine

    await client.post(
        f"/v1/scans/{scan_id}/text",
        json={"text": "Ingredients: MysteryIngredientZ", "regionType": "ingredients"},
        headers=headers,
    )
    an = await client.post(f"/v1/scans/{scan_id}/analyze", json={"depth": "full"}, headers=headers)
    assert an.status_code == 202
    assert an.json()["status"] == "complete"
    rep = (await client.get(f"/v1/scans/{scan_id}/report", headers=headers)).json()
    assert rep["summary"]["overallConcern"] == "insufficient"
    assert rep["references"] == []

    # LLM failure during follow-up Q&A returns honest refusal
    qa = await client.post(
        f"/v1/scans/{scan_id}/questions",
        json={"question": "Tell me about MysteryIngredientZ"},
        headers=headers,
    )
    assert qa.status_code == 200
    assert qa.json()["refused"] is True


@pytest.mark.asyncio
async def test_database_failure_returns_503_without_leaking_secrets(env):
    client, app, _settings, _tmp_dir = env

    async def _broken_db():
        raise OperationalError("SELECT 1", {}, Exception("postgresql://secret:password@db:5432 down"))
        yield  # pragma: no cover

    app.dependency_overrides[get_db] = _broken_db
    # Ensure auth dep isn't hiding the DB failure inside route handler
    from app.db.models.user import User
    app.dependency_overrides[get_current_user] = lambda: User(id="u1", display_name="Test")

    resp = await client.get("/v1/me/scans")
    assert resp.status_code == 503
    body = resp.json()
    assert body["code"] == "database_unavailable"
    assert "password" not in str(body).lower()
    assert "postgresql://" not in str(body).lower()


@pytest.mark.asyncio
async def test_cross_user_privacy_and_access_controls(env):
    client, _app, _settings, _tmp_dir = env
    owner_token = (await client.post("/v1/auth/session")).json()["token"]
    other_token = (await client.post("/v1/auth/session")).json()["token"]
    owner_h = {"Authorization": f"Bearer {owner_token}"}
    other_h = {"Authorization": f"Bearer {other_token}"}

    # Clear shared client cookie jar so Authorization header controls identity strictly
    client.cookies.clear()

    scan_id = (await client.post("/v1/scans", json={"category": "medicines"}, headers=owner_h)).json()["scanId"]
    await client.post(
        f"/v1/scans/{scan_id}/text",
        json={"text": "Active Ingredients: Acetaminophen 500 mg", "regionType": "actives"},
        headers=owner_h,
    )

    for method, path in [
        ("GET", f"/v1/scans/{scan_id}"),
        ("GET", f"/v1/scans/{scan_id}/regions"),
        ("GET", f"/v1/scans/{scan_id}/ingredients"),
        ("POST", f"/v1/scans/{scan_id}/ocr"),
        ("POST", f"/v1/scans/{scan_id}/identify"),
        ("POST", f"/v1/retrieval/scans/{scan_id}"),
        ("POST", f"/v1/scans/{scan_id}/analyze"),
        ("GET", f"/v1/scans/{scan_id}/report"),
        ("GET", f"/v1/scans/{scan_id}/chat"),
        ("POST", f"/v1/scans/{scan_id}/chat"),
        ("GET", f"/v1/scans/{scan_id}/questions"),
        ("DELETE", f"/v1/scans/{scan_id}"),
    ]:
        kwargs: dict[str, Any] = {"headers": other_h}
        if path.endswith("/analyze"):
            kwargs["json"] = {"depth": "full"}
        elif path.endswith("/chat") and method == "POST":
            kwargs["json"] = {"message": "Hi"}
        elif path.endswith("/retrieval/scans/" + scan_id):
            kwargs["json"] = {}
        resp = await client.request(method, path, **kwargs)
        assert resp.status_code == 404, f"IDOR check failed for {method} {path}: got {resp.status_code}"


@pytest.mark.asyncio
async def test_direct_chat_workflow(env):
    client, app, settings, _tmp_dir = env
    # Live retrieval off: this test must not call real external sources.
    app.dependency_overrides[get_settings] = lambda: settings.model_copy(
        update={"llm_provider": "none", "retrieval_enabled_live": False}
    )
    token = (await client.post("/v1/auth/session")).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    created = await client.post("/v1/scans", json={"category": "food"}, headers=headers)
    assert created.status_code == 201
    scan_id = created.json()["scanId"]

    text_resp = await client.post(
        f"/v1/scans/{scan_id}/text",
        json={"text": "Ingredients: Maize Starch, Iodized Salt, Vanilla Flavour", "regionType": "ingredients"},
        headers=headers,
    )
    assert text_resp.status_code == 201

    # Initial direct-to-LLM analysis from extracted text
    chat_init = await client.post(f"/v1/scans/{scan_id}/chat", json={}, headers=headers)
    assert chat_init.status_code == 200
    init_body = chat_init.json()
    assert init_body["scanId"] == scan_id
    assert "Maize Starch" in init_body["extractedText"]
    assert init_body["latestAnswer"]
    assert len(init_body["messages"]) == 1
    assert init_body["messages"][0]["answer"] == init_body["latestAnswer"]

    # Follow-up conversational question
    chat_follow = await client.post(
        f"/v1/scans/{scan_id}/chat",
        json={"message": "Is iodized salt safe in normal amounts?"},
        headers=headers,
    )
    assert chat_follow.status_code == 200
    follow_body = chat_follow.json()
    assert len(follow_body["messages"]) == 2
    assert follow_body["messages"][1]["question"] == "Is iodized salt safe in normal amounts?"
    assert follow_body["messages"][1]["answer"] == follow_body["latestAnswer"]

    # GET /chat returns full history and scan status is complete
    chat_get = await client.get(f"/v1/scans/{scan_id}/chat", headers=headers)
    assert chat_get.status_code == 200
    assert len(chat_get.json()["messages"]) == 2
    scan_detail = (await client.get(f"/v1/scans/{scan_id}", headers=headers)).json()
    assert scan_detail["status"] == "complete"


@pytest.mark.asyncio
async def test_three_free_scans_then_auth_and_separate_user_histories(env):
    client, _app, _settings, _tmp_dir = env

    # User 1 starts as anonymous guest
    guest_token = (await client.post("/v1/auth/session")).json()["token"]
    u1_headers = {"Authorization": f"Bearer {guest_token}"}
    client.cookies.clear()

    # First 3 scans succeed without login/signup
    for i in range(3):
        res = await client.post("/v1/scans", json={"category": "food", "title": f"Guest Scan {i + 1}"}, headers=u1_headers)
        assert res.status_code == 201

    me_before = (await client.get("/v1/auth/me", headers=u1_headers)).json()
    assert me_before["isAnonymous"] is True
    assert me_before["scanCount"] == 3
    assert me_before["freeScanLimit"] == 3

    # 4th scan as guest must require sign up / login
    blocked = await client.post("/v1/scans", json={"category": "food", "title": "Guest Scan 4"}, headers=u1_headers)
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "auth_required_after_limit"

    # User 1 registers -> upgrades guest account, keeps 3 scans, unlocks 4th+ scan
    reg1 = await client.post(
        "/v1/auth/register",
        json={"displayName": "Alice", "email": "alice@example.com", "password": "password123"},
        headers=u1_headers,
    )
    assert reg1.status_code == 201
    u1_reg_headers = {"Authorization": f"Bearer {reg1.json()['token']}"}
    client.cookies.clear()

    fourth = await client.post("/v1/scans", json={"category": "food", "title": "Alice Scan 4"}, headers=u1_reg_headers)
    assert fourth.status_code == 201

    u1_history = (await client.get("/v1/me/scans", headers=u1_reg_headers)).json()["items"]
    assert len(u1_history) == 4

    # User 2 registers fresh -> completely separate history
    reg2 = await client.post(
        "/v1/auth/register",
        json={"displayName": "Bob", "email": "bob@example.com", "password": "password456"},
    )
    assert reg2.status_code == 201
    u2_headers = {"Authorization": f"Bearer {reg2.json()['token']}"}
    client.cookies.clear()

    assert (await client.get("/v1/me/scans", headers=u2_headers)).json()["items"] == []
    bob_scan = await client.post("/v1/scans", json={"category": "cosmetics", "title": "Bob Cream"}, headers=u2_headers)
    assert bob_scan.status_code == 201
    assert len((await client.get("/v1/me/scans", headers=u2_headers)).json()["items"]) == 1

    # Logging back in as Alice returns Alice's 4 scans, not Bob's
    login1 = await client.post(
        "/v1/auth/login",
        json={"email": "alice@example.com", "password": "password123"},
    )
    assert login1.status_code == 200
    alice_login_headers = {"Authorization": f"Bearer {login1.json()['token']}"}
    alice_titles = {item["title"] for item in (await client.get("/v1/me/scans", headers=alice_login_headers)).json()["items"]}
    assert "Alice Scan 4" in alice_titles
    assert "Bob Cream" not in alice_titles
