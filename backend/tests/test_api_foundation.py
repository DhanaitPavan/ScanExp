import hashlib
from pathlib import Path
import tempfile

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import configure_database, dispose_engine, get_engine
from app.main import create_app


@pytest.fixture
def tmp_storage_dir() -> Path:
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def test_settings(tmp_storage_dir: Path) -> Settings:
    db_file = tmp_storage_dir / "test.db"
    return Settings(
        app_env="test",
        secret_key="test-secret-key-with-at-least-32-characters-ok",
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
        local_storage_dir=str(tmp_storage_dir / "uploads"),
        cors_allowed_origins="http://localhost:3000",
        max_upload_bytes=1024 * 1024,
        max_upload_images_per_scan=2,
        retrieval_enabled_live=False,
    )


@pytest_asyncio.fixture
async def client(test_settings: Settings):
    configure_database(test_settings.database_url)
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac

    await dispose_engine()


def make_minimal_png() -> bytes:
    return b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


@pytest.mark.asyncio
async def test_health_endpoints(client: AsyncClient):
    live = await client.get("/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "ok"
    assert live.headers["X-Content-Type-Options"] == "nosniff"
    assert "X-Request-ID" in live.headers

    ready = await client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json()["checks"]["database"]["status"] == "ok"

    overall = await client.get("/health")
    assert overall.status_code == 200
    assert overall.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_cors_and_metadata(client: AsyncClient):
    resp = await client.get(
        "/v1/meta/categories",
        headers={"Origin": "http://localhost:3000"},
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert len(resp.json()["items"]) == 5

    grades = await client.get("/v1/meta/evidence-grades")
    assert grades.status_code == 200
    assert len(grades.json()["items"]) == 5


@pytest.mark.asyncio
async def test_auth_required_for_protected_routes(client: AsyncClient):
    resp = await client.get("/v1/me/scans")
    assert resp.status_code == 401
    assert resp.json()["code"] == "unauthorized"


@pytest.mark.asyncio
async def test_upload_validation_and_full_scan_lifecycle(client: AsyncClient):
    session_resp = await client.post("/v1/auth/session")
    assert session_resp.status_code == 201
    token = session_resp.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Idempotent scan creation
    create_resp = await client.post(
        "/v1/scans",
        json={"category": "cosmetics", "locale": "en"},
        headers={**headers, "Idempotency-Key": "idem-1"},
    )
    assert create_resp.status_code == 201
    scan_id = create_resp.json()["scanId"]

    create_dup = await client.post(
        "/v1/scans",
        json={"category": "cosmetics", "locale": "en"},
        headers={**headers, "Idempotency-Key": "idem-1"},
    )
    assert create_dup.status_code == 201
    assert create_dup.json()["scanId"] == scan_id

    # Reject disallowed MIME type
    bad_mime = await client.post(
        f"/v1/scans/{scan_id}/images",
        json={
            "images": [
                {
                    "filename": "evil.svg",
                    "contentType": "image/svg+xml",
                    "size": 100,
                    "sha256": "a" * 64,
                }
            ]
        },
        headers=headers,
    )
    assert bad_mime.status_code == 415

    # Reject oversized file
    too_big = await client.post(
        f"/v1/scans/{scan_id}/images",
        json={
            "images": [
                {
                    "filename": "huge.png",
                    "contentType": "image/png",
                    "size": 1024 * 1024 + 1,
                    "sha256": "a" * 64,
                }
            ]
        },
        headers=headers,
    )
    assert too_big.status_code == 413

    # Register valid PNG image
    png = make_minimal_png()
    digest = hashlib.sha256(png).hexdigest()
    reg_resp = await client.post(
        f"/v1/scans/{scan_id}/images",
        json={
            "images": [
                {
                    "filename": "../label.png",
                    "contentType": "image/png",
                    "size": len(png),
                    "sha256": digest,
                }
            ]
        },
        headers=headers,
    )
    assert reg_resp.status_code == 201
    target = reg_resp.json()["images"][0]
    upload_path = target["uploadUrl"].replace("http://testserver", "")

    # Reject spoofed magic bytes even with matching SHA-256
    bad_sig = await client.put(upload_path, content=b"not-a-png-file-at-all")
    assert bad_sig.status_code in {400, 415}

    # Upload real PNG bytes
    put_resp = await client.put(upload_path, content=png)
    assert put_resp.status_code == 200

    # Complete upload
    complete_resp = await client.post(
        f"/v1/scans/{scan_id}/images/{target['imageId']}/complete",
        headers=headers,
    )
    assert complete_resp.status_code == 200
    assert complete_resp.json()["verifiedSha256"] == digest

    # Manual text + edit region + update category
    text_resp = await client.post(
        f"/v1/scans/{scan_id}/text",
        json={"text": "Water, Glycerin, Niacinamide", "regionType": "ingredients"},
        headers=headers,
    )
    assert text_resp.status_code == 201
    region_id = text_resp.json()["regions"][0]["id"]

    edit_resp = await client.patch(
        f"/v1/scans/{scan_id}/regions/{region_id}",
        json={"text": "Aqua, Glycerin, Niacinamide"},
        headers=headers,
    )
    assert edit_resp.status_code == 200
    assert edit_resp.json()["text"] == "Aqua, Glycerin, Niacinamide"

    cat_resp = await client.patch(
        f"/v1/scans/{scan_id}/category",
        json={"category": "food"},
        headers=headers,
    )
    assert cat_resp.status_code == 200
    assert cat_resp.json()["category"] == "food"

    # Report not ready before analysis runs
    pre_report = await client.get(f"/v1/scans/{scan_id}/report", headers=headers)
    assert pre_report.status_code == 404
    assert pre_report.json()["code"] == "report_not_ready"

    # Analyze executes evidence-only analysis and persists validated report JSON
    analyze_resp = await client.post(
        f"/v1/scans/{scan_id}/analyze",
        json={"depth": "full"},
        headers=headers,
    )
    assert analyze_resp.status_code == 202
    assert analyze_resp.json()["status"] == "complete"

    report_resp = await client.get(f"/v1/scans/{scan_id}/report", headers=headers)
    assert report_resp.status_code == 200
    assert report_resp.json()["meta"]["scanId"] == scan_id

    # Follow-up question persisted with honest refusal
    q_resp = await client.post(
        f"/v1/scans/{scan_id}/questions",
        json={"question": "Is this safe for kids?"},
        headers=headers,
    )
    assert q_resp.status_code == 200
    assert q_resp.json()["refused"] is True

    q_list = await client.get(f"/v1/scans/{scan_id}/questions", headers=headers)
    assert q_list.status_code == 200
    assert len(q_list.json()["items"]) == 1

    # History & stats
    history = await client.get("/v1/me/scans", headers=headers)
    assert history.status_code == 200
    assert len(history.json()["items"]) == 1

    stats = await client.get("/v1/me/stats", headers=headers)
    assert stats.status_code == 200
    assert stats.json()["totalScans"] == 1
    assert len(stats.json()["weeklyActivity"]) == 8

    # Profile & export
    prof = await client.put(
        "/v1/me/profile",
        json={"displayName": "Ada", "retentionDays": 7},
        headers=headers,
    )
    assert prof.status_code == 200
    assert prof.json()["retentionDays"] == 7

    export = await client.get("/v1/me/export", headers=headers)
    assert export.status_code == 200
    assert export.json()["profile"]["displayName"] == "Ada"
    assert len(export.json()["scans"]) == 1

    # Cross-user IDOR protection
    other = await client.post("/v1/auth/session")
    other_headers = {"Authorization": f"Bearer {other.json()['token']}"}
    idor = await client.get(f"/v1/scans/{scan_id}", headers=other_headers)
    assert idor.status_code == 404

    # Delete account cascades cleanly
    del_resp = await client.delete("/v1/me", headers=headers)
    assert del_resp.status_code == 204

    after = await client.get("/v1/me/scans", headers=headers)
    assert after.status_code == 401
