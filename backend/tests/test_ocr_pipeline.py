import hashlib
import io
from pathlib import Path
import tempfile

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import configure_database, dispose_engine, get_engine
from app.main import create_app


def _require_imaging_deps():
    PIL = pytest.importorskip("PIL")
    pytest.importorskip("numpy")
    pytest.importorskip("cv2")
    return PIL


def _load_font(size: int = 34):
    from PIL import ImageFont

    candidates = [
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\calibri.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if Path(path).is_file():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def make_label_image(
    lines: list[str],
    *,
    fmt: str = "PNG",
    size: tuple[int, int] = (1100, 420),
    bg_color: tuple[int, int, int] = (255, 255, 255),
    text_color: tuple[int, int, int] = (15, 15, 15),
    font_size: int = 36,
    blur_radius: float = 0.0,
    rotate_exif_90: bool = False,
    add_noise: bool = False,
) -> bytes:
    from PIL import Image, ImageDraw, ImageFilter
    import numpy as np

    img = Image.new("RGB", size, bg_color)
    draw = ImageDraw.Draw(img)
    font = _load_font(font_size)

    y = 40
    for line in lines:
        draw.text((40, y), line, fill=text_color, font=font)
        y += font_size + 28

    if blur_radius > 0:
        img = img.filter(ImageFilter.GaussianBlur(radius=blur_radius))

    if add_noise:
        arr = np.array(img, dtype=np.int16)
        rng = np.random.default_rng(42)
        noise = rng.integers(-18, 18, size=arr.shape)
        img = Image.fromarray(np.clip(arr + noise, 0, 255).astype(np.uint8), mode="RGB")

    save_kwargs: dict = {}
    if rotate_exif_90 and fmt.upper() == "JPEG":
        # Rotate pixels 90° CCW and set EXIF orientation=6 (rotate 90° CW to view upright)
        img = img.rotate(90, expand=True)
        exif = img.getexif()
        exif[274] = 6
        save_kwargs["exif"] = exif.tobytes()

    if fmt.upper() == "JPEG":
        save_kwargs["quality"] = 92

    buf = io.BytesIO()
    img.save(buf, format=fmt.upper(), **save_kwargs)
    return buf.getvalue()


@pytest.fixture
def tmp_storage_dir() -> Path:
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def ocr_settings(tmp_storage_dir: Path) -> Settings:
    db_file = tmp_storage_dir / "ocr_test.db"
    return Settings(
        app_env="test",
        secret_key="test-secret-key-with-at-least-32-characters-ok",
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
        local_storage_dir=str(tmp_storage_dir / "uploads"),
        cors_allowed_origins="http://localhost:3000",
        max_upload_bytes=10 * 1024 * 1024,
        max_upload_images_per_scan=6,
        ocr_provider="auto",
    )


@pytest_asyncio.fixture
async def client(ocr_settings: Settings):
    configure_database(ocr_settings.database_url)
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    app = create_app(ocr_settings)
    app.dependency_overrides[get_settings] = lambda: ocr_settings

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac

    await dispose_engine()


async def _create_scan_and_upload(
    client: AsyncClient,
    headers: dict[str, str],
    images: list[tuple[str, str, bytes]],
    category: str = "cosmetics",
) -> str:
    scan_resp = await client.post("/v1/scans", json={"category": category, "locale": "en"}, headers=headers)
    assert scan_resp.status_code == 201
    scan_id = scan_resp.json()["scanId"]

    reg_resp = await client.post(
        f"/v1/scans/{scan_id}/images",
        json={
            "images": [
                {
                    "filename": name,
                    "contentType": mime,
                    "size": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                }
                for name, mime, data in images
            ]
        },
        headers=headers,
    )
    assert reg_resp.status_code == 201
    targets = reg_resp.json()["images"]
    for (_, _, data), target in zip(images, targets):
        put_path = target["uploadUrl"].replace("http://testserver", "")
        put_resp = await client.put(put_path, content=data)
        assert put_resp.status_code == 200
        comp_resp = await client.post(
            f"/v1/scans/{scan_id}/images/{target['imageId']}/complete",
            headers=headers,
        )
        assert comp_resp.status_code == 200
    return scan_id


def test_image_preprocessing_quality_and_corruption():
    _require_imaging_deps()
    from app.pipeline.image_processing import ImageProcessingError, prepare_image_for_ocr

    # Corrupt bytes must fail cleanly
    with pytest.raises(ImageProcessingError):
        prepare_image_for_ocr(b"\x89PNG\r\n\x1a\ncorrupt-payload")

    # Clean PNG
    clean_png = make_label_image(["Ingredients: Water, Glycerin, Niacinamide"], fmt="PNG")
    prep_clean = prepare_image_for_ocr(clean_png)
    assert prep_clean.quality.detected_mime == "image/png"
    assert prep_clean.quality.width == 1100

    # WebP supported
    clean_webp = make_label_image(["Ingredients: Water, Citric Acid"], fmt="WEBP")
    prep_webp = prepare_image_for_ocr(clean_webp)
    assert prep_webp.quality.detected_mime == "image/webp"

    # EXIF orientation corrected & metadata stripped from preview
    rotated_jpg = make_label_image(["Ingredients: Aqua, Panthenol"], fmt="JPEG", rotate_exif_90=True)
    prep_rot = prepare_image_for_ocr(rotated_jpg)
    assert prep_rot.quality.orientation_corrected is True
    assert "orientation_corrected" in prep_rot.quality.flags
    assert prep_rot.quality.width > prep_rot.quality.height  # restored upright

    # Verify preview PNG contains no EXIF
    from PIL import Image
    preview_img = Image.open(io.BytesIO(prep_rot.preview_png))
    assert len(preview_img.getexif()) == 0

    # Blurry image flagged
    blurry = make_label_image(["Ingredients: Water, Glycerin"], fmt="PNG", blur_radius=6.0)
    prep_blur = prepare_image_for_ocr(blurry)
    assert "blurry" in prep_blur.quality.flags

    # Dark / dim image flagged and adaptive threshold generated
    dark = make_label_image(
        ["Ingredients: Water, Glycerin"],
        fmt="PNG",
        bg_color=(35, 35, 35),
        text_color=(100, 100, 100),
    )
    prep_dark = prepare_image_for_ocr(dark)
    assert "dark" in prep_dark.quality.flags
    assert prep_dark.ocr_threshold_png is not None

    # Low-resolution image flagged and upscaled
    small = make_label_image(["Ingredients: Water"], fmt="PNG", size=(360, 140), font_size=22)
    prep_small = prepare_image_for_ocr(small)
    assert "low_resolution" in prep_small.quality.flags


@pytest.mark.asyncio
async def test_multi_image_ocr_dedup_quality_and_user_correction(client: AsyncClient):
    _require_imaging_deps()
    from app.pipeline.ocr_engine import get_ocr_engine

    session = await client.post("/v1/auth/session")
    headers = {"Authorization": f"Bearer {session.json()['token']}"}

    img_clean_png = make_label_image(
        [
            "Ingredients: Water, Glycerin, Niacinamide, Citric Acid",
            "Warnings: For external use only.",
        ],
        fmt="PNG",
    )
    # Exact duplicate of img_clean_png (must be skipped)
    img_duplicate_exact = img_clean_png
    # Second distinct WebP containing an overlapping line + new directions line
    img_overlap_webp = make_label_image(
        [
            "Warnings: For external use only.",
            "Directions: Apply gently to clean skin.",
        ],
        fmt="WEBP",
    )
    # Rotated EXIF JPEG
    img_rotated_jpg = make_label_image(
        ["Active Ingredients: Zinc Oxide 15%, Titanium Dioxide 5%"],
        fmt="JPEG",
        rotate_exif_90=True,
    )

    scan_id = await _create_scan_and_upload(
        client,
        headers,
        [
            ("panel1.png", "image/png", img_clean_png),
            ("panel1-dup.png", "image/png", img_duplicate_exact),
            ("panel2.webp", "image/webp", img_overlap_webp),
            ("panel3-rot.jpg", "image/jpeg", img_rotated_jpg),
        ],
    )

    ocr_resp = await client.post(f"/v1/scans/{scan_id}/ocr", headers=headers)
    assert ocr_resp.status_code == 200
    summary = ocr_resp.json()
    assert summary["duplicateImagesSkipped"] >= 1
    assert summary["imagesProcessed"] == 3

    scan_detail = (await client.get(f"/v1/scans/{scan_id}", headers=headers)).json()
    # Preview endpoint works for owner and rejects other users
    first_img_id = scan_detail["images"][0]["id"]
    prev = await client.get(f"/v1/scans/{scan_id}/images/{first_img_id}/preview", headers=headers)
    assert prev.status_code == 200
    assert prev.headers["content-type"] == "image/png"
    assert "private" in prev.headers["cache-control"]

    other = await client.post("/v1/auth/session")
    other_headers = {"Authorization": f"Bearer {other.json()['token']}"}
    idor_prev = await client.get(f"/v1/scans/{scan_id}/images/{first_img_id}/preview", headers=other_headers)
    assert idor_prev.status_code == 404

    if get_ocr_engine("auto") is not None:
        all_text = " ".join(r["text"] for r in scan_detail["regions"]).lower()
        assert "glycerin" in all_text
        assert "niacinamide" in all_text
        assert "citric" in all_text
        assert "zinc" in all_text
        # Overlapping warning line should be deduplicated
        assert summary["deduplicatedLines"] >= 1
        assert all_text.count("for external use only") == 1

        # Ordering preserved: Water before Glycerin before Niacinamide
        names = [ing["rawText"].lower() for ing in scan_detail["ingredients"]]
        water_idx = next((i for i, n in enumerate(names) if "water" in n), -1)
        glyc_idx = next((i for i, n in enumerate(names) if "glycerin" in n), -1)
        niac_idx = next((i for i, n in enumerate(names) if "niacinamide" in n), -1)
        assert 0 <= water_idx < glyc_idx < niac_idx

        # User correction re-parses ordered ingredients
        ing_region = next(r for r in scan_detail["regions"] if r["regionType"] == "ingredients")
        patch_resp = await client.patch(
            f"/v1/scans/{scan_id}/regions/{ing_region['id']}",
            json={"text": "Ingredients: Aqua, Glycerin, Panthenol"},
            headers=headers,
        )
        assert patch_resp.status_code == 200
        refreshed = (await client.get(f"/v1/scans/{scan_id}", headers=headers)).json()
        refreshed_names = [i["rawText"].lower() for i in refreshed["ingredients"]]
        assert "aqua" in refreshed_names
        assert "panthenol" in refreshed_names


@pytest.mark.asyncio
async def test_blank_and_low_quality_never_invent_text(client: AsyncClient):
    _require_imaging_deps()
    from app.pipeline.ocr_engine import get_ocr_engine

    session = await client.post("/v1/auth/session")
    headers = {"Authorization": f"Bearer {session.json()['token']}"}

    blank = make_label_image([], fmt="PNG", size=(900, 400))
    dim_noisy = make_label_image(
        ["Ingredients: Water, Glycerin, Tocopherol"],
        fmt="JPEG",
        bg_color=(55, 55, 55),
        text_color=(165, 165, 165),
        add_noise=True,
    )
    scan_id = await _create_scan_and_upload(
        client,
        headers,
        [
            ("blank.png", "image/png", blank),
            ("dim.jpg", "image/jpeg", dim_noisy),
        ],
    )
    resp = await client.post(f"/v1/scans/{scan_id}/ocr", headers=headers)
    assert resp.status_code == 200
    data = resp.json()

    if get_ocr_engine("auto") is not None:
        # Blank image must be flagged unreadable and produce 0 regions for itself
        detail = (await client.get(f"/v1/scans/{scan_id}", headers=headers)).json()
        blank_img = next(img for img in detail["images"] if img["pageNo"] == 1)
        assert "unreadable_text" in blank_img["qualityFlags"]
        blank_regions = [r for r in detail["regions"] if r["imageId"] == blank_img["id"]]
        assert blank_regions == []
        assert data["unreadableImages"] >= 1


def test_noisy_custard_label_cleanup_and_identification():
    from app.pipeline.ingredient_identifier import identify_single_ingredient
    from app.pipeline.segmentation import clean_ocr_label_text

    noisy = (
        "Maize Starch,;lodlzed Salt? Anificial Dist. - Pu Flavouring Substance (Vanilla)t "
        "Synthetic Food Colours (INS 102, LICENSE i INS 122). (N) WEIK Senngsjze"
    )
    cleaned = clean_ocr_label_text(noisy)
    assert "Maize Starch" in cleaned
    assert "Iodized Salt" in cleaned
    assert "Artificial" in cleaned
    assert "Flavouring Substance (Vanilla)," in cleaned
    assert "INS 102" in cleaned
    assert "INS 122" in cleaned
    assert "LICENSE" not in cleaned
    assert "lodlzed" not in cleaned
    assert "Anificial" not in cleaned

    assert identify_single_ingredient("Maize Starch", position=1, category="food").canonical_id == "ing-maize-starch"
    assert identify_single_ingredient("Iodized Salt", position=2, category="food").canonical_id == "ing-iodized-salt"
    assert identify_single_ingredient("Artificial Flavouring Substance (Vanilla)", position=3, category="food").canonical_id == "ing-vanillin"
    assert identify_single_ingredient("INS 122", position=4, category="food").canonical_id == "ing-carmoisine"
    assert identify_single_ingredient("INS 110", position=5, category="food").canonical_id == "ing-sunset-yellow"
    assert identify_single_ingredient("INS 102", position=6, category="food").canonical_id == "ing-tartrazine"


@pytest.mark.asyncio
async def test_vision_jpeg_preprocessing_and_groq_vision_fallback():
    _require_imaging_deps()
    import httpx
    from app.pipeline.image_processing import prepare_image_for_ocr
    from app.pipeline.vision_ocr import extract_with_vision_llm

    dark_label = make_label_image(
        ["Ingredients: Maize Starch, Iodized Salt"],
        fmt="JPEG",
        bg_color=(50, 50, 50),
        text_color=(190, 190, 190),
    )
    prepared = prepare_image_for_ocr(dark_label)
    assert prepared.vision_jpeg.startswith(b"\xff\xd8\xff")
    assert len(prepared.vision_jpeg) > 1000

    seen_models: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        import json as _json

        payload = _json.loads(request.content.decode("utf-8"))
        seen_models.append(payload["model"])
        if payload["model"] == "qwen/qwen3.8-27b":
            return httpx.Response(503, json={"error": "model overloaded"})
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": _json.dumps(
                                {
                                    "productName": "Custard Powder",
                                    "ingredientsText": "Maize Starch, Iodized Salt, Artificial Flavouring Substance (Vanilla)",
                                    "activesText": "",
                                    "nutritionText": "",
                                    "warningsText": "",
                                    "directionsText": "",
                                }
                            )
                        }
                    }
                ]
            },
        )

    settings = Settings(
        app_env="test",
        llm_provider="groq",
        llm_api_key="gsk_test_key",
        llm_vision_model="qwen/qwen3.8-27b",
        llm_model="allam-2-7b",
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(_handler)) as mock_client:
        res = await extract_with_vision_llm(
            prepared.vision_jpeg,
            settings=settings,
            mime_type="image/jpeg",
            http_client=mock_client,
        )

    assert seen_models == [
        "qwen/qwen3.8-27b",
        "allam-2-7b",
    ]
    assert res is not None
    assert res.engine == "groq_vision"
    assert "Maize Starch, Iodized Salt, Artificial Flavouring Substance (Vanilla)" in res.raw_text

