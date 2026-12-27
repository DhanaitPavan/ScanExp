"""Regression tests for live chat evidence, concern badges, photo expiry and limits."""

import asyncio
from datetime import timedelta
import hashlib
from pathlib import Path

from httpx import ASGITransport, AsyncClient
import pytest
import pytest_asyncio
from sqlalchemy import event, select

import app.api.v1.scans as scans_api
from app.core.config import Settings, get_settings
from app.db.base import Base, utcnow
from app.db.models.knowledge import CanonicalIngredient, EvidenceChunk
from app.db.models.scan import ScanImage
from app.db.session import configure_database, dispose_engine, get_engine, get_session_factory
from app.main import create_app
import app.retrieval.orchestrator as orchestrator_module
from app.retrieval.base import RetrievedPassage, SourceFetchResult, build_citation_id
from app.services.retention import processed_preview_key, purge_expired_images
from app.services.storage import get_storage_backend

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


class _Source:
    source_kind = "regulatory"
    supported_categories = frozenset({"cosmetics", "food", "medicines", "supplements", "other"})
    base_url = "https://source.test"

    def __init__(self, source_id: str, delay: float = 0.0) -> None:
        self.source_id = source_id
        self.source_name = f"Source {source_id}"
        self.delay = delay

    async def fetch(self, query, client):  # noqa: ARG002
        await asyncio.sleep(self.delay)
        passage = RetrievedPassage(
            citation_id=build_citation_id(self.source_id, query.canonical_id),
            source_id=self.source_id,
            source=self.source_name,
            source_kind="regulatory",
            title="Title",
            identifier=query.canonical_id,
            published_date="2026-01-01",
            excerpt=f"{self.source_id} passage about {query.name}",
            study_type="Regulatory",
            evidence_grade="high",
            url="https://source.test/item",
            retrieved_at=utcnow(),
            ingredient_id=query.canonical_id,
        )
        return SourceFetchResult(
            source_id=self.source_id,
            source_name=self.source_name,
            source_kind="regulatory",
            status="ok",
            passages=[passage],
        )


class _RecordingLlm:
    provider_name = "fake"
    model_name = "fake"
    is_configured = True

    def __init__(self) -> None:
        self.system_prompts: list[str] = []

    async def generate_text(self, *, system_prompt, messages, temperature=0.2):  # noqa: ARG002
        self.system_prompts.append(system_prompt)
        return "Best to skip."


@pytest_asyncio.fixture
async def ctx(tmp_path: Path, monkeypatch):
    settings = Settings(
        _env_file=None,
        app_env="test",
        secret_key="test-secret-key-with-at-least-32-characters-ok",
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'fix.db').as_posix()}",
        local_storage_dir=str(tmp_path / "uploads"),
        client_ip_header="cf-connecting-ip",
        retrieval_timeout_seconds=1.0,
    )
    configure_database(settings.database_url)

    # SQLite ignores foreign keys unless asked; Postgres always enforces them.
    @event.listens_for(get_engine().sync_engine, "connect")
    def _enforce_foreign_keys(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    async with get_engine().begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    llm = _RecordingLlm()
    sources = [_Source("efsa"), _Source("fda"), _Source("slow", delay=30)]
    monkeypatch.setattr(scans_api, "get_llm_provider", lambda _settings: llm)
    monkeypatch.setattr(orchestrator_module, "get_default_connectors", lambda _settings: sources)

    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, app, settings, llm
    await dispose_engine()


async def _guest(client: AsyncClient, ip: str = "203.0.113.1") -> dict[str, str]:
    response = await client.post("/v1/auth/session", headers={"cf-connecting-ip": ip})
    assert response.status_code == 201, response.text
    client.cookies.clear()
    return {"Authorization": f"Bearer {response.json()['token']}", "cf-connecting-ip": ip}


async def _scan(client: AsyncClient, headers: dict[str, str], category: str = "food") -> str:
    response = await client.post("/v1/scans", json={"category": category}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["scanId"]


async def _scan_with_text(client, headers, category: str = "food") -> str:
    scan_id = await _scan(client, headers, category)
    response = await client.post(
        f"/v1/scans/{scan_id}/text",
        json={"text": "Ingredients: Sugar, Salt, Citric Acid, Sodium Benzoate"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return scan_id


@pytest.mark.asyncio
async def test_chat_gets_evidence_even_when_one_source_is_slow(ctx):
    client, _app, _settings, llm = ctx
    headers = await _guest(client)
    scan_id = await _scan_with_text(client, headers)

    response = await client.post(f"/v1/scans/{scan_id}/chat", json={}, headers=headers)

    assert response.status_code == 200, response.text
    prompt = llm.system_prompts[-1]
    assert "efsa passage about" in prompt
    assert "slow passage" not in prompt
    assert "fda passage" not in prompt  # drug labels are not used for food


@pytest.mark.asyncio
async def test_looked_up_evidence_can_be_cached(ctx, monkeypatch):
    client, app, settings, _llm = ctx
    sources = [_Source("efsa"), _Source("fda")]
    monkeypatch.setattr(orchestrator_module, "get_default_connectors", lambda _settings: sources)
    headers = await _guest(client)
    scan_id = await _scan_with_text(client, headers)

    await client.post(f"/v1/scans/{scan_id}/chat", json={}, headers=headers)

    async with get_session_factory()() as db:
        chunks = (await db.execute(select(EvidenceChunk))).scalars().all()
        assert chunks
        for chunk in chunks:
            assert await db.get(CanonicalIngredient, chunk.ingredient_id) is not None

    page = await client.get(f"/v1/ingredients/{chunks[0].ingredient_id}")
    assert page.status_code == 200, page.text
    assert page.json()["references"]


@pytest.mark.asyncio
async def test_full_report_completes_with_retrieved_evidence(ctx, monkeypatch):
    client, _app, _settings, _llm = ctx
    monkeypatch.setattr(
        orchestrator_module, "get_default_connectors", lambda _settings: [_Source("efsa")]
    )
    headers = await _guest(client)
    scan_id = await _scan_with_text(client, headers)

    response = await client.post(
        f"/v1/scans/{scan_id}/analyze", json={"depth": "full"}, headers=headers
    )
    report = await client.get(f"/v1/scans/{scan_id}/report", headers=headers)

    assert response.status_code == 202, response.text
    assert report.status_code == 200, report.text
    assert report.json()["references"]


@pytest.mark.asyncio
async def test_drug_labels_are_used_for_medicines(ctx):
    client, _app, _settings, llm = ctx
    headers = await _guest(client)
    scan_id = await _scan_with_text(client, headers, "medicines")

    await client.post(f"/v1/scans/{scan_id}/chat", json={}, headers=headers)

    assert "fda passage about" in llm.system_prompts[-1]


@pytest.mark.asyncio
async def test_chat_does_not_rate_the_product(ctx):
    client, _app, _settings, _llm = ctx
    headers = await _guest(client)
    scan_id = await _scan_with_text(client, headers)

    await client.post(f"/v1/scans/{scan_id}/chat", json={}, headers=headers)
    scan = (await client.get(f"/v1/scans/{scan_id}", headers=headers)).json()

    assert scan["status"] == "complete"
    assert scan["overallConcern"] is None


async def _upload_photo(client, headers, scan_id: str) -> str:
    registered = await client.post(
        f"/v1/scans/{scan_id}/images",
        json={
            "images": [
                {
                    "filename": "label.png",
                    "contentType": "image/png",
                    "size": len(PNG),
                    "sha256": hashlib.sha256(PNG).hexdigest(),
                }
            ]
        },
        headers=headers,
    )
    target = registered.json()["images"][0]
    assert (await client.put(target["uploadUrl"], content=PNG)).status_code == 200
    done = await client.post(
        f"/v1/scans/{scan_id}/images/{target['imageId']}/complete", headers=headers
    )
    assert done.status_code == 200
    return target["imageId"]


async def _image(image_id: str) -> ScanImage:
    async with get_session_factory()() as db:
        return (await db.execute(select(ScanImage).where(ScanImage.id == image_id))).scalar_one()


@pytest.mark.asyncio
async def test_expired_photos_are_deleted_and_hidden(ctx):
    client, _app, settings, _llm = ctx
    headers = await _guest(client)
    scan_id = await _scan(client, headers)
    image_id = await _upload_photo(client, headers, scan_id)
    storage = get_storage_backend(settings)
    key = (await _image(image_id)).storage_key
    storage.put_bytes(processed_preview_key(key), PNG)

    async with get_session_factory()() as db:
        assert await purge_expired_images(db, storage) == 0  # not yet due
        image = (await db.execute(select(ScanImage))).scalar_one()
        image.expires_at = utcnow() - timedelta(seconds=1)
        await db.commit()

    # Refused as soon as it expires, even before the cleanup has run.
    preview = f"/v1/scans/{scan_id}/images/{image_id}/preview"
    assert (await client.get(preview, headers=headers)).status_code == 404

    async with get_session_factory()() as db:
        assert await purge_expired_images(db, storage) == 1
        assert await purge_expired_images(db, storage) == 0

    assert not storage.exists(key)
    assert not storage.exists(processed_preview_key(key))
    scan = (await client.get(f"/v1/scans/{scan_id}", headers=headers)).json()
    assert scan["images"] == []
    assert scan["imageCount"] == 0


@pytest.mark.asyncio
async def test_shorter_retention_applies_to_existing_photos(ctx):
    client, _app, settings, _llm = ctx
    headers = await _guest(client)
    scan_id = await _scan(client, headers)
    image_id = await _upload_photo(client, headers, scan_id)
    key = (await _image(image_id)).storage_key
    async with get_session_factory()() as db:
        image = (await db.execute(select(ScanImage))).scalar_one()
        image.created_at = utcnow() - timedelta(days=3)
        await db.commit()

    updated = await client.put("/v1/me/profile", json={"retentionDays": 1}, headers=headers)

    assert updated.status_code == 200, updated.text
    assert not get_storage_backend(settings).exists(key)
    assert (await _image(image_id)).quality_flags == ["expired"]


@pytest.mark.asyncio
async def test_deleting_a_scan_does_not_return_a_free_scan(ctx):
    client, _app, _settings, _llm = ctx
    headers = await _guest(client)
    ids = [await _scan(client, headers) for _ in range(3)]
    await client.delete(f"/v1/scans/{ids[0]}", headers=headers)

    again = await client.post("/v1/scans", json={"category": "food"}, headers=headers)

    assert again.status_code == 403
    assert again.json()["code"] == "auth_required_after_limit"
    assert (await client.get("/v1/auth/me", headers=headers)).json()["scanCount"] == 3


@pytest.mark.asyncio
async def test_third_guest_scan_can_still_be_analyzed(ctx):
    client, app, settings, _llm = ctx
    app.dependency_overrides[get_settings] = lambda: settings.model_copy(
        update={"retrieval_enabled_live": False}
    )
    headers = await _guest(client)
    await _scan(client, headers)
    await _scan(client, headers)
    third = await _scan_with_text(client, headers)

    response = await client.post(
        f"/v1/scans/{third}/analyze", json={"depth": "full"}, headers=headers
    )

    assert response.status_code == 202, response.text


@pytest.mark.asyncio
async def test_new_guest_sessions_share_a_per_address_scan_limit(ctx):
    client, app, settings, _llm = ctx
    app.dependency_overrides[get_settings] = lambda: settings.model_copy(
        update={"rate_limit_guest_scans_per_ip_day": 2}
    )
    for _ in range(2):
        await _scan(client, await _guest(client))

    blocked = await client.post(
        "/v1/scans", json={"category": "food"}, headers=await _guest(client)
    )
    other_address = await client.post(
        "/v1/scans", json={"category": "food"}, headers=await _guest(client, "203.0.113.2")
    )

    assert blocked.status_code == 429
    assert blocked.json()["code"] == "rate_limited"
    assert other_address.status_code == 201


@pytest.mark.asyncio
async def test_password_guessing_is_limited(ctx):
    client, _app, _settings, _llm = ctx

    async def attempt(ip: str) -> int:
        response = await client.post(
            "/v1/auth/login",
            json={"email": "a@example.com", "password": "wrong"},
            headers={"cf-connecting-ip": ip},
        )
        return response.status_code

    codes = [await attempt("203.0.113.9") for _ in range(12)]

    assert codes == [401] * 10 + [429] * 2
    assert await attempt("198.51.100.7") == 401  # another address is unaffected


@pytest.mark.asyncio
async def test_ai_requests_are_limited_per_user(ctx):
    client, app, settings, llm = ctx
    app.dependency_overrides[get_settings] = lambda: settings.model_copy(
        update={"rate_limit_ai_per_user_hour": 2, "retrieval_enabled_live": False}
    )
    headers = await _guest(client)
    scan_id = await _scan_with_text(client, headers)

    codes = []
    for _ in range(3):
        response = await client.post(f"/v1/scans/{scan_id}/chat", json={}, headers=headers)
        codes.append(response.status_code)

    assert codes == [200, 200, 429]
    assert len(llm.system_prompts) == 2  # the blocked request never reached the model


@pytest.mark.asyncio
async def test_editing_or_removing_a_text_block_does_not_duplicate_text(ctx):
    client, _app, _settings, _llm = ctx
    headers = await _guest(client)
    scan_id = await _scan(client, headers)
    for text, kind in [("Ingredients: Sugar, Salt", "ingredients"), ("Contains milk", "warnings")]:
        await client.post(
            f"/v1/scans/{scan_id}/text",
            json={"text": text, "regionType": kind},
            headers=headers,
        )

    async def regions():
        return (await client.get(f"/v1/scans/{scan_id}", headers=headers)).json()["regions"]

    first, second = await regions()
    await client.patch(
        f"/v1/scans/{scan_id}/regions/{first['id']}",
        json={"text": "Ingredients: Sugar, Sea Salt"},
        headers=headers,
    )
    assert [r["text"] for r in await regions()] == ["Ingredients: Sugar, Sea Salt", "Contains milk"]

    other = await _guest(client)
    denied = await client.delete(f"/v1/scans/{scan_id}/regions/{second['id']}", headers=other)
    assert denied.status_code == 404

    removed = await client.delete(f"/v1/scans/{scan_id}/regions/{second['id']}", headers=headers)
    assert removed.status_code == 204
    assert [r["text"] for r in await regions()] == ["Ingredients: Sugar, Sea Salt"]
    scan = (await client.get(f"/v1/scans/{scan_id}", headers=headers)).json()
    assert all("milk" not in i["rawText"].lower() for i in scan["ingredients"])
