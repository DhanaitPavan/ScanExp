from pathlib import Path
import tempfile

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import configure_database, dispose_engine, get_engine
from app.main import create_app
from app.pipeline.ingredient_identifier import (
    group_by_role,
    identify_and_classify_regions,
    identify_single_ingredient,
    search_catalog,
)
from app.pipeline.segmentation import SegmentedRegion


def test_identification_by_all_name_types_and_preserves_raw_text():
    cases = [
        # Common name
        ("Vitamin C 10%", "cosmetics", "ing-ascorbic-acid", "exact_common", "10%"),
        # Scientific name
        ("Camellia sinensis", "cosmetics", "ing-green-tea-extract", "exact_scientific", None),
        ("Withania somnifera", "supplements", "ing-ashwagandha", "exact_scientific", None),
        # Chemical / IUPAC names
        ("Nicotinamide", "cosmetics", "ing-niacinamide", "exact_chemical", None),
        ("2-Hydroxybenzoic acid", "cosmetics", "ing-salicylic-acid", "exact_scientific", None),
        ("o-Hydroxybenzoic acid", "cosmetics", "ing-salicylic-acid", "exact_chemical", None),
        # Synonym / INCI / UK spelling
        ("Aqua", "cosmetics", "ing-water", "exact_synonym", None),
        ("Glycerine", "cosmetics", "ing-glycerin", "exact_common", None),
        # Abbreviations
        ("SLS", "cosmetics", "ing-sodium-lauryl-sulfate", "exact_abbreviation", None),
        ("SLES", "cosmetics", "ing-sodium-laureth-sulfate", "exact_abbreviation", None),
        ("MSG", "food", "ing-msg", "exact_abbreviation", None),
        ("CoQ10 100 mg", "supplements", "ing-coq10", "exact_abbreviation", "100 mg"),
        ("Vit D3 (1000 IU)", "supplements", "ing-cholecalciferol", "exact_abbreviation", "1000 IU"),
        # Identifiers (E-number, INS, CAS)
        ("E-330", "food", "ing-citric-acid", "exact_identifier", None),
        ("INS 211", "food", "ing-sodium-benzoate", "exact_identifier", None),
        ("CAS 50-81-7", "supplements", "ing-ascorbic-acid", "exact_identifier", None),
    ]
    for raw, category, expected_id, expected_match_type, expected_amount in cases:
        res = identify_single_ingredient(raw, position=1, category=category)  # type: ignore[arg-type]
        assert res.raw_text == raw, f"raw_text must be preserved verbatim for {raw}"
        assert res.canonical_id == expected_id, f"expected {expected_id} for {raw}, got {res.canonical_id}"
        assert res.status == "resolved", f"expected resolved for {raw}, got {res.status} ({res.ambiguity_reason})"
        assert res.match_type == expected_match_type, f"expected {expected_match_type} for {raw}, got {res.match_type}"
        assert res.stated_amount == expected_amount


def test_similar_names_are_never_assumed_to_be_the_same_substance():
    distinct_pairs = [
        ("SLS", "SLES", "cosmetics"),
        ("Niacin", "Niacinamide", "supplements"),
        ("Glycolic acid", "Glycerin", "cosmetics"),
        ("Glycerin", "Glycine", "supplements"),
        ("Ascorbic acid", "Citric acid", "food"),
        ("Lactic acid", "Lactose", "food"),
        ("Creatine monohydrate", "Creatinine", "supplements"),
        ("Beta-alanine", "L-Alanine", "supplements"),
        ("Tartrazine", "Sunset Yellow FCF", "food"),
        ("Sodium benzoate", "Sodium bicarbonate", "food"),
        ("Potassium sorbate", "Potassium chloride", "food"),
        ("Sucrose", "Dextrose", "food"),
        ("Methylparaben", "Propylparaben", "cosmetics"),
        ("Retinol", "Retinyl palmitate", "cosmetics"),
        ("Zinc oxide", "Titanium dioxide", "cosmetics"),
        ("Pseudoephedrine", "Phenylephrine", "medicines"),
        ("Vitamin D3", "Vitamin D2", "supplements"),
        ("Cyanocobalamin", "Methylcobalamin", "supplements"),
    ]
    for name_a, name_b, category in distinct_pairs:
        a = identify_single_ingredient(name_a, position=1, category=category)  # type: ignore[arg-type]
        b = identify_single_ingredient(name_b, position=2, category=category)  # type: ignore[arg-type]
        assert a.canonical_id is not None and b.canonical_id is not None
        assert a.canonical_id != b.canonical_id, f"{name_a} and {name_b} must remain distinct!"

    # Conflicting parenthetical names must be flagged uncertain, never silently collapsed
    conflict = identify_single_ingredient("Niacin (Niacinamide)", position=1, category="supplements")
    assert conflict.status == "uncertain"
    assert conflict.canonical_id is None
    assert {c.canonical_id for c in conflict.candidates} == {"ing-niacin", "ing-niacinamide"}

    # Fuzzy near-match inside a distinct-substance group must stay uncertain and surface look-alike peers
    fuzzy_sls = identify_single_ingredient("Sodium lauryl sulphat", position=1, category="cosmetics")
    assert fuzzy_sls.status == "uncertain"
    assert fuzzy_sls.match_type == "fuzzy_candidate"
    assert fuzzy_sls.canonical_id is None
    cand_ids = {c.canonical_id for c in fuzzy_sls.candidates}
    assert "ing-sodium-lauryl-sulfate" in cand_ids
    assert "ing-sodium-laureth-sulfate" in cand_ids


def test_ambiguous_aliases_and_unknown_items():
    ambiguous_cases = [
        ("BHA", "cosmetics", {"ing-salicylic-acid", "ing-butylated-hydroxyanisole"}),
        ("Vitamin B3", "supplements", {"ing-niacinamide", "ing-niacin"}),
        ("Vitamin D", "supplements", {"ing-cholecalciferol", "ing-ergocalciferol"}),
        ("Vitamin B12", "supplements", {"ing-cyanocobalamin", "ing-methylcobalamin"}),
        ("Alcohol", "cosmetics", {"ing-ethanol", "ing-isopropyl-alcohol", "ing-cetyl-alcohol", "ing-cetearyl-alcohol"}),
        ("Magnesium", "supplements", {"ing-magnesium-oxide", "ing-magnesium-citrate", "ing-magnesium-glycinate", "ing-magnesium-stearate"}),
        ("Paraben", "cosmetics", {"ing-methylparaben", "ing-propylparaben", "ing-butylparaben"}),
        ("HA", "cosmetics", {"ing-hyaluronic-acid", "ing-sodium-hyaluronate"}),
    ]
    for raw, category, expected_set in ambiguous_cases:
        res = identify_single_ingredient(raw, position=1, category=category)  # type: ignore[arg-type]
        assert res.status == "uncertain", f"expected uncertain for {raw} in {category}"
        assert res.match_type == "ambiguous_alias"
        assert res.canonical_id is None
        assert res.ambiguity_reason
        assert expected_set.issubset({c.canonical_id for c in res.candidates})

    # Clarifying parenthetical resolves an otherwise ambiguous alias cleanly
    clarified = identify_single_ingredient("Vitamin B3 (Niacinamide)", position=1, category="supplements")
    assert clarified.status == "resolved"
    assert clarified.canonical_id == "ing-niacinamide"
    assert clarified.raw_text == "Vitamin B3 (Niacinamide)"

    # Low OCR confidence downgrades even an exact match to uncertain for user verification
    low_ocr = identify_single_ingredient("Glycerin", position=1, category="cosmetics", ocr_confidence=0.62)
    assert low_ocr.status == "uncertain"
    assert low_ocr.canonical_id == "ing-glycerin"
    assert low_ocr.ambiguity_reason is not None

    # Completely unknown fictional name must stay unresolved with no fabricated match
    unknown = identify_single_ingredient("Ostre11in-4", position=1, category="cosmetics")
    assert unknown.status == "unresolved"
    assert unknown.canonical_id is None
    assert unknown.match_type == "none"
    assert unknown.candidates == []


def test_category_specific_rules_and_role_separation():
    # Ascorbic acid changes role by category
    cos = identify_single_ingredient("Ascorbic acid", position=1, category="cosmetics")
    food = identify_single_ingredient("Ascorbic acid", position=1, category="food")
    supp = identify_single_ingredient("Ascorbic acid", position=1, category="supplements")
    assert cos.role == "active"
    assert food.role == "food_additive"
    assert supp.role == "nutrient"

    # BHA is unambiguous E320 antioxidant in packaged food, but ambiguous in cosmetics
    bha_food = identify_single_ingredient("BHA", position=1, category="food")
    bha_cos = identify_single_ingredient("BHA", position=1, category="cosmetics")
    assert bha_food.status == "resolved"
    assert bha_food.canonical_id == "ing-butylated-hydroxyanisole"
    assert bha_food.role == "food_additive"
    assert bha_cos.status == "uncertain"

    # Sodium bicarbonate changes role by category
    assert identify_single_ingredient("Baking soda", position=1, category="food").role == "food_additive"
    assert identify_single_ingredient("Sodium bicarbonate", position=1, category="medicines").role == "active"

    # Full separation of active, inactive, nutrients, food additives, warnings, and other content
    regions = [
        ("reg-1", SegmentedRegion(image_id=None, region_type="actives", text="Active Ingredients: Acetaminophen 500 mg", mean_confidence=0.98)),
        ("reg-2", SegmentedRegion(image_id=None, region_type="ingredients", text="Ingredients: Microcrystalline cellulose, Citric acid, Sodium benzoate", mean_confidence=0.96)),
        ("reg-3", SegmentedRegion(image_id=None, region_type="nutrition_facts", text="Nutrition Facts: Protein 20g, Sodium 150mg", mean_confidence=0.95)),
        ("reg-4", SegmentedRegion(image_id=None, region_type="warnings", text="Warnings: Do not exceed recommended dose.", mean_confidence=0.97)),
        ("reg-5", SegmentedRegion(image_id=None, region_type="claims", text="Doctor recommended", mean_confidence=0.99)),
    ]
    items = identify_and_classify_regions(regions, category="food")
    groups = group_by_role(items)
    assert [i.canonical_id for i in groups.active] == ["ing-acetaminophen"]
    assert groups.active[0].stated_amount == "500 mg"
    assert [i.canonical_id for i in groups.inactive] == ["ing-microcrystalline-cellulose"] or any(
        i.canonical_id == "ing-microcrystalline-cellulose" for i in groups.food_additives
    )
    assert {i.canonical_id for i in groups.food_additives} >= {"ing-citric-acid", "ing-sodium-benzoate"}
    assert {i.canonical_id for i in groups.nutrients} >= {"ing-protein", "ing-sodium"}
    assert len(groups.warnings) == 1
    assert groups.warnings[0].raw_text == "Warnings: Do not exceed recommended dose."
    assert len(groups.other) == 1


def test_catalog_search_supports_synonyms_abbreviations_and_identifiers():
    assert any(e.canonical_id == "ing-sodium-lauryl-sulfate" for e in search_catalog("SLS"))
    assert any(e.canonical_id == "ing-green-tea-extract" for e in search_catalog("Camellia sinensis"))
    assert any(e.canonical_id == "ing-citric-acid" for e in search_catalog("E330"))
    assert any(e.canonical_id == "ing-ascorbic-acid" for e in search_catalog("50-81-7"))
    assert any(e.canonical_id == "ing-niacinamide" for e in search_catalog("nicotinamide"))


@pytest.fixture
def tmp_storage_dir() -> Path:
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def id_settings(tmp_storage_dir: Path) -> Settings:
    db_file = tmp_storage_dir / "id_test.db"
    return Settings(
        app_env="test",
        secret_key="test-secret-key-with-at-least-32-characters-ok",
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
        local_storage_dir=str(tmp_storage_dir / "uploads"),
        cors_allowed_origins="http://localhost:3000",
    )


@pytest_asyncio.fixture
async def client(id_settings: Settings):
    configure_database(id_settings.database_url)
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    app = create_app(id_settings)
    app.dependency_overrides[get_settings] = lambda: id_settings
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as ac:
        yield ac

    await dispose_engine()


@pytest.mark.asyncio
async def test_api_identification_grouping_category_switch_and_confirmation(client: AsyncClient):
    session = await client.post("/v1/auth/session")
    headers = {"Authorization": f"Bearer {session.json()['token']}"}

    create = await client.post("/v1/scans", json={"category": "cosmetics", "locale": "en"}, headers=headers)
    assert create.status_code == 201
    scan_id = create.json()["scanId"]

    # Add ingredients (including exact, ambiguous, and unknown), nutrition, and warnings
    await client.post(
        f"/v1/scans/{scan_id}/text",
        json={
            "text": "Ingredients: Aqua, Ascorbic acid, BHA, SLS, MysteryCompoundX",
            "regionType": "ingredients",
        },
        headers=headers,
    )
    await client.post(
        f"/v1/scans/{scan_id}/text",
        json={"text": "Warnings: Avoid contact with eyes.", "regionType": "warnings"},
        headers=headers,
    )

    ident = await client.post(f"/v1/scans/{scan_id}/identify", headers=headers)
    assert ident.status_code == 200
    body = ident.json()
    assert body["categoryRulesApplied"] == "cosmetics"
    assert body["ambiguousCount"] == 1  # BHA in cosmetics
    assert body["unresolvedCount"] == 1  # MysteryCompoundX
    assert any(i["canonicalId"] == "ing-ascorbic-acid" for i in body["groups"]["active"])
    assert any(i["canonicalId"] == "ing-water" for i in body["groups"]["inactive"])
    assert len(body["groups"]["warnings"]) == 1

    # Confirm ambiguous BHA -> salicylic acid and unknown item -> unknown
    bha_item = next(i for i in body["items"] if i["rawText"] == "BHA")
    unknown_item = next(i for i in body["items"] if i["rawText"] == "MysteryCompoundX")
    confirm = await client.put(
        f"/v1/scans/{scan_id}/ingredients/confirmation",
        json={
            "items": [
                {"itemId": bha_item["itemId"], "canonicalId": "ing-salicylic-acid"},
                {"itemId": unknown_item["itemId"], "status": "unknown"},
            ]
        },
        headers=headers,
    )
    assert confirm.status_code == 200
    confirmed_items = confirm.json()["items"]
    bha_after = next(i for i in confirmed_items if i["itemId"] == bha_item["itemId"])
    assert bha_after["status"] == "resolved"
    assert bha_after["canonicalId"] == "ing-salicylic-acid"
    assert bha_after["matchType"] == "user_confirmed"
    assert bha_after["rawText"] == "BHA"

    # Switch category to food -> Ascorbic acid becomes food_additive and BHA resolves to E320!
    cat_switch = await client.patch(
        f"/v1/scans/{scan_id}/category",
        json={"category": "food"},
        headers=headers,
    )
    assert cat_switch.status_code == 200
    ings_food = (await client.get(f"/v1/scans/{scan_id}/ingredients", headers=headers)).json()
    assert ings_food["categoryRulesApplied"] == "food"
    assert any(i["canonicalId"] == "ing-ascorbic-acid" for i in ings_food["groups"]["foodAdditives"])
    assert any(i["canonicalId"] == "ing-butylated-hydroxyanisole" for i in ings_food["groups"]["foodAdditives"])

    # Search & detail endpoints fall back cleanly to curated canonical catalog
    search = await client.get("/v1/ingredients/search", params={"q": "SLES"})
    assert search.status_code == 200
    assert any(item["canonicalId"] == "ing-sodium-laureth-sulfate" for item in search.json()["items"])

    detail = await client.get("/v1/ingredients/ing-sodium-laureth-sulfate")
    assert detail.status_code == 200
    assert detail.json()["identifiers"]["cas"] == "9004-82-4"
