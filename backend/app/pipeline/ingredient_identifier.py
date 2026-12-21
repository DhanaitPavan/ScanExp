from dataclasses import dataclass, field
from difflib import SequenceMatcher
import re
from typing import Literal
import unicodedata

from app.pipeline.ingredient_catalog import (
    AMBIGUOUS_ALIASES,
    CANONICAL_ENTRIES,
    CATALOG_BY_ID,
    CATEGORY_ALIAS_OVERRIDES,
    CanonicalEntry,
    Category,
    IngredientRole,
    find_distinct_group_peers,
)
from app.pipeline.segmentation import SegmentedRegion, _HEADER_PREFIX_RE, _split_top_level, normalize_for_dedup
from app.schemas.common import RegionType

MatchType = Literal[
    "exact_common",
    "exact_scientific",
    "exact_chemical",
    "exact_synonym",
    "exact_abbreviation",
    "exact_identifier",
    "fuzzy_candidate",
    "ambiguous_alias",
    "user_confirmed",
    "none",
]

_AMOUNT_RE = re.compile(
    r"[\(\[]?\s*(\d+(?:[.,]\d+)?)\s*(%|mg|mcg|µg|ug|g|iu|ml|kcal)(?![a-z])\s*[\)\]]?",
    re.I,
)
_PAREN_CONTENT_RE = re.compile(r"\(([^()]{2,80})\)")
_E_NUMBER_RE = re.compile(r"\b(?:E|INS)[-\s]?(\d{3,4}[a-z]?)\b", re.I)
_CAS_RE = re.compile(r"\b(\d{2,7}-\d{2}-\d)\b")

_SPELLING_MAP: dict[str, str] = {
    "sulphate": "sulfate",
    "sulphates": "sulfates",
    "colour": "color",
    "colours": "colors",
    "flavour": "flavor",
    "flavours": "flavors",
    "glycerine": "glycerin",
    "fibre": "fiber",
}

_LOW_OCR_CONFIDENCE = 0.80
_FUZZY_THRESHOLD = 0.82
_AMBIGUITY_SCORE_MARGIN = 0.07

_CATEGORY_KEYWORDS: dict[Category, tuple[str, ...]] = {
    "cosmetics": ("aqua", "inci", "fragrance", "parfum", "niacinamide", "retinol", "dimethicone", "phenoxyethanol", "for external use", "spf", "apply to skin", "cetearyl"),
    "medicines": ("active ingredients", "drug facts", "acetaminophen", "ibuprofen", "aspirin", "diphenhydramine", "dextromethorphan", "guaifenesin", "cetirizine", "pseudoephedrine", "phenylephrine", "oral suspension"),
    "supplements": ("supplement facts", "creatine", "beta-alanine", "citrulline", "whey protein", "coq10", "ashwagandha", "melatonin", "serving size", "daily value", "pre-workout", "proprietary blend"),
    "food": ("nutrition facts", "nutrition information", "serving", "calories", "high-fructose", "monosodium glutamate", "maltodextrin", "wheat flour", "cane sugar", "allura red", "tartrazine"),
}


@dataclass
class CandidateMatch:
    canonical_id: str
    name: str
    score: float


@dataclass
class IdentifiedIngredient:
    position: int
    raw_text: str  # Original extracted text, strictly preserved verbatim
    canonical_id: str | None
    canonical_name: str | None
    confidence: float
    status: Literal["resolved", "uncertain", "unresolved", "unknown"]
    role: IngredientRole
    match_type: MatchType
    matched_term: str | None = None
    stated_amount: str | None = None
    identifiers: dict[str, str] = field(default_factory=dict)
    ambiguity_reason: str | None = None
    source_region_id: str | None = None
    candidates: list[CandidateMatch] = field(default_factory=list)


@dataclass
class IdentificationGroups:
    active: list[IdentifiedIngredient] = field(default_factory=list)
    inactive: list[IdentifiedIngredient] = field(default_factory=list)
    nutrients: list[IdentifiedIngredient] = field(default_factory=list)
    food_additives: list[IdentifiedIngredient] = field(default_factory=list)
    warnings: list[IdentifiedIngredient] = field(default_factory=list)
    other: list[IdentifiedIngredient] = field(default_factory=list)


# Precomputed lookup index: normalized term -> list[(CanonicalEntry, match_type, original_term)]
_TERM_INDEX: dict[str, list[tuple[CanonicalEntry, MatchType, str]]] = {}
_IDENTIFIER_INDEX: dict[str, tuple[CanonicalEntry, str]] = {}


def normalize_lookup_text(text: str) -> str:
    """Normalize punctuation, accents, and UK/US spelling strictly for lookup (never overwrites raw_text)."""
    decomposed = unicodedata.normalize("NFKD", text)
    ascii_text = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    lowered = ascii_text.lower().replace("β", "beta").replace("α", "alpha").replace("µ", "u")
    # Standardize E-330 / E 330 -> e330
    lowered = re.sub(r"\be[-\s]+(\d{3,4}[a-z]?)\b", r"e\1", lowered)
    lowered = re.sub(r"\bins[-\s]+(\d{3,4}[a-z]?)\b", r"e\1", lowered)
    lowered = re.sub(r"[^a-z0-9%+\- ]+", " ", lowered)
    tokens = []
    for tok in lowered.split():
        cleaned = tok.strip("-")
        if not cleaned:
            continue
        tokens.append(_SPELLING_MAP.get(cleaned, cleaned))
    return " ".join(tokens).strip()


def _build_indexes() -> None:
    if _TERM_INDEX:
        return
    for entry in CANONICAL_ENTRIES:
        groups: list[tuple[tuple[str, ...], MatchType]] = [
            ((entry.name,), "exact_common"),
            (entry.common_names, "exact_common"),
            (entry.scientific_names, "exact_scientific"),
            (entry.chemical_names, "exact_chemical"),
            (entry.synonyms, "exact_synonym"),
            (entry.abbreviations, "exact_abbreviation"),
        ]
        for terms, match_type in groups:
            for term in terms:
                norm = normalize_lookup_text(term)
                if not norm:
                    continue
                bucket = _TERM_INDEX.setdefault(norm, [])
                if not any(existing[0].canonical_id == entry.canonical_id for existing in bucket):
                    bucket.append((entry, match_type, term))

        for id_kind, id_val in entry.identifiers.items():
            norm_id = normalize_lookup_text(id_val)
            if norm_id:
                _IDENTIFIER_INDEX[f"{id_kind}:{norm_id}"] = (entry, id_val)
                if id_kind in {"cas", "eNumber", "unii"}:
                    _IDENTIFIER_INDEX[norm_id] = (entry, id_val)


_build_indexes()


def extract_stated_amount(raw_text: str) -> tuple[str, str | None]:
    """Extract an inline stated amount (e.g. '15%', '200 mg') and return (cleaned_name, amount)."""
    match = _AMOUNT_RE.search(raw_text)
    if not match:
        return raw_text.strip(), None
    raw_unit = match.group(2)
    unit = "IU" if raw_unit.lower() == "iu" else ("µg" if raw_unit.lower() in {"ug", "µg"} else raw_unit)
    amount = f"{match.group(1)}{'' if unit == '%' else ' '}{unit}"
    cleaned = (raw_text[: match.start()] + " " + raw_text[match.end() :]).strip()
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.;:-")
    return cleaned or raw_text.strip(), amount


def _exact_lookup(term: str) -> list[tuple[CanonicalEntry, MatchType, str]]:
    norm = normalize_lookup_text(term)
    if not norm:
        return []
    return list(_TERM_INDEX.get(norm, ()))


def _identifier_lookup(raw_text: str) -> tuple[CanonicalEntry, str] | None:
    cas_match = _CAS_RE.search(raw_text)
    if cas_match:
        hit = _IDENTIFIER_INDEX.get(f"cas:{normalize_lookup_text(cas_match.group(1))}")
        if hit:
            return hit
    e_match = _E_NUMBER_RE.search(raw_text)
    if e_match:
        key = f"eNumber:e{e_match.group(1).lower()}"
        hit = _IDENTIFIER_INDEX.get(key)
        if hit:
            return hit
    # Direct INCI / identifier match when entire string is an identifier
    norm = normalize_lookup_text(raw_text)
    return _IDENTIFIER_INDEX.get(norm)


def _fuzzy_candidates(query_norm: str, category: Category, limit: int = 4) -> list[CandidateMatch]:
    if len(query_norm) < 4:
        return []
    best_by_id: dict[str, tuple[CanonicalEntry, float]] = {}

    for term_norm, entries in _TERM_INDEX.items():
        if len(term_norm) < 4:
            continue
        # Quick length bound to avoid noisy partial matches
        max_len = max(len(query_norm), len(term_norm))
        if abs(len(query_norm) - len(term_norm)) / max_len > 0.45:
            continue
        ratio = SequenceMatcher(None, query_norm, term_norm).ratio()
        if ratio < _FUZZY_THRESHOLD:
            continue
        for entry, _, _ in entries:
            # Tiny category relevance tie-breaker only (never overrides real mismatch)
            bonus = 0.015 if category in entry.categories else 0.0
            score = round(min(0.99, ratio + bonus), 3)
            prev = best_by_id.get(entry.canonical_id)
            if prev is None or score > prev[1]:
                best_by_id[entry.canonical_id] = (entry, score)

    ranked = sorted(best_by_id.values(), key=lambda item: item[1], reverse=True)
    return [
        CandidateMatch(canonical_id=entry.canonical_id, name=entry.name, score=score)
        for entry, score in ranked[:limit]
    ]


def _resolve_role(
    entry: CanonicalEntry | None,
    *,
    category: Category,
    region_type: RegionType,
) -> IngredientRole:
    if region_type == "warnings":
        return "warning"
    if region_type == "actives":
        return "active"
    if region_type == "nutrition_facts":
        return "nutrient"
    if region_type == "claims" or region_type == "noise":
        return "other"

    if entry is not None:
        return entry.role_for_category(category)

    if region_type == "supplement_facts":
        return "nutrient"
    return "other"


def identify_single_ingredient(
    raw_text: str,
    *,
    position: int,
    category: Category,
    region_type: RegionType = "ingredients",
    ocr_confidence: float = 1.0,
    source_region_id: str | None = None,
) -> IdentifiedIngredient:
    """Identify and normalize a single extracted ingredient without conflating distinct substances."""
    preserved_raw = raw_text.strip()
    without_amount, stated_amount = extract_stated_amount(preserved_raw)

    # Warning / non-ingredient regions preserve original text and stay separated
    if region_type == "warnings":
        return IdentifiedIngredient(
            position=position,
            raw_text=preserved_raw,
            canonical_id=None,
            canonical_name=None,
            confidence=round(ocr_confidence, 2),
            status="resolved" if ocr_confidence >= _LOW_OCR_CONFIDENCE else "uncertain",
            role="warning",
            match_type="none",
            stated_amount=stated_amount,
            source_region_id=source_region_id,
        )

    if region_type in {"claims", "noise", "directions"}:
        return IdentifiedIngredient(
            position=position,
            raw_text=preserved_raw,
            canonical_id=None,
            canonical_name=None,
            confidence=round(ocr_confidence, 2),
            status="resolved" if ocr_confidence >= _LOW_OCR_CONFIDENCE else "uncertain",
            role="other",
            match_type="none",
            stated_amount=stated_amount,
            source_region_id=source_region_id,
        )

    # Extract optional parenthetical term(s), e.g., "Vitamin C (L-ascorbic acid)" or "Aqua (Water)"
    paren_terms = _PAREN_CONTENT_RE.findall(without_amount)
    base_name = _PAREN_CONTENT_RE.sub("", without_amount).strip(" ,.;:-")
    if not base_name:
        base_name = without_amount

    norm_base = normalize_lookup_text(base_name)
    norm_full = normalize_lookup_text(without_amount)

    # 1. Exact identifier match (CAS / E-number / INS / UNII)
    id_hit = _identifier_lookup(without_amount)
    if id_hit is not None:
        entry, matched_id = id_hit
        # Verify parenthetical doesn't explicitly conflict with another distinct substance
        conflicting_paren = _find_conflicting_paren_entry(entry, paren_terms)
        if conflicting_paren is not None:
            return IdentifiedIngredient(
                position=position,
                raw_text=preserved_raw,
                canonical_id=None,
                canonical_name=None,
                confidence=round(min(0.65, ocr_confidence), 2),
                status="uncertain",
                role=_resolve_role(None, category=category, region_type=region_type),
                match_type="ambiguous_alias",
                matched_term=matched_id,
                stated_amount=stated_amount,
                ambiguity_reason=(
                    f"Identifier '{matched_id}' ({entry.name}) conflicts with "
                    f"'{conflicting_paren.name}' in the same label item."
                ),
                source_region_id=source_region_id,
                candidates=[
                    CandidateMatch(canonical_id=entry.canonical_id, name=entry.name, score=0.72),
                    CandidateMatch(canonical_id=conflicting_paren.canonical_id, name=conflicting_paren.name, score=0.68),
                ],
            )
        role = _resolve_role(entry, category=category, region_type=region_type)
        # In food, E-number matches explicitly indicate a food additive
        if category == "food" and _E_NUMBER_RE.search(without_amount) and role == "other":
            role = "food_additive"
        return IdentifiedIngredient(
            position=position,
            raw_text=preserved_raw,
            canonical_id=entry.canonical_id,
            canonical_name=entry.name,
            confidence=round(min(0.98, ocr_confidence), 2),
            status="resolved" if ocr_confidence >= _LOW_OCR_CONFIDENCE else "uncertain",
            role=role,
            match_type="exact_identifier",
            matched_term=matched_id,
            stated_amount=stated_amount,
            identifiers=dict(entry.identifiers),
            ambiguity_reason=(
                "Exact identifier match, but OCR confidence on this text is low — please confirm."
                if ocr_confidence < _LOW_OCR_CONFIDENCE
                else None
            ),
            source_region_id=source_region_id,
        )

    # 2. Category-specific alias override (e.g., BHA in food -> E320 antioxidant)
    overrides = CATEGORY_ALIAS_OVERRIDES.get(category, {})
    if norm_base in overrides:
        entry = CATALOG_BY_ID[overrides[norm_base]]
        return IdentifiedIngredient(
            position=position,
            raw_text=preserved_raw,
            canonical_id=entry.canonical_id,
            canonical_name=entry.name,
            confidence=round(min(0.94, ocr_confidence), 2),
            status="resolved" if ocr_confidence >= _LOW_OCR_CONFIDENCE else "uncertain",
            role=_resolve_role(entry, category=category, region_type=region_type),
            match_type="exact_abbreviation",
            matched_term=base_name,
            stated_amount=stated_amount,
            identifiers=dict(entry.identifiers),
            source_region_id=source_region_id,
        )

    # 3. Ambiguous alias check (never silently pick one distinct substance!)
    ambig = AMBIGUOUS_ALIASES.get(norm_base) or AMBIGUOUS_ALIASES.get(norm_full)
    if ambig is not None:
        candidate_ids, reason = ambig
        candidates = [
            CandidateMatch(
                canonical_id=cid,
                name=CATALOG_BY_ID[cid].name,
                score=round(max(0.40, 0.78 - idx * 0.08), 2),
            )
            for idx, cid in enumerate(candidate_ids)
            if cid in CATALOG_BY_ID
        ]
        # If the user printed a clarifying parenthetical (e.g., "Vitamin B3 (Niacinamide)"), resolve it!
        if paren_terms:
            for p_term in paren_terms:
                p_hits = _exact_lookup(p_term)
                if len(p_hits) == 1 and p_hits[0][0].canonical_id in candidate_ids:
                    chosen, match_type, matched = p_hits[0]
                    return IdentifiedIngredient(
                        position=position,
                        raw_text=preserved_raw,
                        canonical_id=chosen.canonical_id,
                        canonical_name=chosen.name,
                        confidence=round(min(0.96, ocr_confidence), 2),
                        status="resolved" if ocr_confidence >= _LOW_OCR_CONFIDENCE else "uncertain",
                        role=_resolve_role(chosen, category=category, region_type=region_type),
                        match_type=match_type,
                        matched_term=matched,
                        stated_amount=stated_amount,
                        identifiers=dict(chosen.identifiers),
                        source_region_id=source_region_id,
                    )
        return IdentifiedIngredient(
            position=position,
            raw_text=preserved_raw,
            canonical_id=None,
            canonical_name=None,
            confidence=round(min(0.60, ocr_confidence), 2),
            status="uncertain",
            role=_resolve_role(None, category=category, region_type=region_type),
            match_type="ambiguous_alias",
            matched_term=base_name,
            stated_amount=stated_amount,
            ambiguity_reason=reason,
            source_region_id=source_region_id,
            candidates=candidates,
        )

    # 4. Exact lookup on base name, full name, or parenthetical names
    hits = _exact_lookup(base_name) or _exact_lookup(without_amount)
    if not hits and paren_terms:
        for p_term in paren_terms:
            hits = _exact_lookup(p_term)
            if hits:
                break

    if len(hits) == 1:
        entry, match_type, matched_term = hits[0]
        conflicting = _find_conflicting_paren_entry(entry, paren_terms)
        if conflicting is not None:
            return IdentifiedIngredient(
                position=position,
                raw_text=preserved_raw,
                canonical_id=None,
                canonical_name=None,
                confidence=round(min(0.62, ocr_confidence), 2),
                status="uncertain",
                role=_resolve_role(None, category=category, region_type=region_type),
                match_type="ambiguous_alias",
                matched_term=matched_term,
                stated_amount=stated_amount,
                ambiguity_reason=(
                    f"'{base_name}' ({entry.name}) and the parenthetical text ({conflicting.name}) "
                    "refer to chemically distinct substances."
                ),
                source_region_id=source_region_id,
                candidates=[
                    CandidateMatch(canonical_id=entry.canonical_id, name=entry.name, score=0.70),
                    CandidateMatch(canonical_id=conflicting.canonical_id, name=conflicting.name, score=0.70),
                ],
            )
        return IdentifiedIngredient(
            position=position,
            raw_text=preserved_raw,
            canonical_id=entry.canonical_id,
            canonical_name=entry.name,
            confidence=round(min(0.97, ocr_confidence), 2),
            status="resolved" if ocr_confidence >= _LOW_OCR_CONFIDENCE else "uncertain",
            role=_resolve_role(entry, category=category, region_type=region_type),
            match_type=match_type,
            matched_term=matched_term,
            stated_amount=stated_amount,
            identifiers=dict(entry.identifiers),
            ambiguity_reason=(
                "Matched an exact name, but OCR confidence is low — please confirm the spelling."
                if ocr_confidence < _LOW_OCR_CONFIDENCE
                else None
            ),
            source_region_id=source_region_id,
        )

    if len(hits) > 1:
        return IdentifiedIngredient(
            position=position,
            raw_text=preserved_raw,
            canonical_id=None,
            canonical_name=None,
            confidence=round(min(0.65, ocr_confidence), 2),
            status="uncertain",
            role=_resolve_role(None, category=category, region_type=region_type),
            match_type="ambiguous_alias",
            matched_term=base_name,
            stated_amount=stated_amount,
            ambiguity_reason=f"'{base_name}' matches multiple distinct substances; please select the exact one.",
            source_region_id=source_region_id,
            candidates=[
                CandidateMatch(canonical_id=e.canonical_id, name=e.name, score=0.75)
                for e, _, _ in hits[:4]
            ],
        )

    # 5. Conservative fuzzy candidate matching with distinct-substance protection.
    # Never auto-resolve via fuzzy matching: always surface as 'uncertain' for human confirmation.
    fuzzy = _fuzzy_candidates(norm_base, category=category, limit=4)
    if fuzzy:
        top = fuzzy[0]
        # Ensure chemically distinct look-alike peers are also surfaced so user doesn't miss the distinction
        peer_ids = find_distinct_group_peers(top.canonical_id)
        existing_ids = {c.canonical_id for c in fuzzy}
        for pid in peer_ids:
            if pid not in existing_ids and pid in CATALOG_BY_ID:
                peer_entry = CATALOG_BY_ID[pid]
                peer_score = round(
                    max(
                        SequenceMatcher(None, norm_base, normalize_lookup_text(peer_entry.name)).ratio(),
                        0.40,
                    ),
                    3,
                )
                fuzzy.append(CandidateMatch(canonical_id=pid, name=peer_entry.name, score=peer_score))
        fuzzy = sorted(fuzzy, key=lambda c: c.score, reverse=True)[:4]

        if peer_ids:
            reason = (
                f"No exact match found for '{base_name}'. Similar-sounding names may represent "
                "chemically distinct substances — please confirm which one appears on the label."
            )
        elif len(fuzzy) > 1 and (fuzzy[0].score - fuzzy[1].score) <= _AMBIGUITY_SCORE_MARGIN:
            reason = (
                f"'{base_name}' closely resembles multiple distinct ingredients "
                f"({fuzzy[0].name}, {fuzzy[1].name}). Please confirm."
            )
        else:
            reason = (
                f"Possible match for '{base_name}' ({fuzzy[0].name}), not confirmed as an exact "
                "chemical/INCI/synonym match. Please verify."
            )

        return IdentifiedIngredient(
            position=position,
            raw_text=preserved_raw,
            canonical_id=None,
            canonical_name=None,
            confidence=round(min(fuzzy[0].score * 0.85, ocr_confidence), 2),
            status="uncertain",
            role=_resolve_role(None, category=category, region_type=region_type),
            match_type="fuzzy_candidate",
            matched_term=None,
            stated_amount=stated_amount,
            ambiguity_reason=reason,
            source_region_id=source_region_id,
            candidates=fuzzy,
        )

    # 6. Completely unresolved — never invent a match!
    return IdentifiedIngredient(
        position=position,
        raw_text=preserved_raw,
        canonical_id=None,
        canonical_name=None,
        confidence=round(min(0.45, ocr_confidence), 2),
        status="unresolved",
        role=_resolve_role(None, category=category, region_type=region_type),
        match_type="none",
        stated_amount=stated_amount,
        ambiguity_reason="No matching substance found in the ingredient catalog. Confirm manually or mark as unknown.",
        source_region_id=source_region_id,
    )


def _find_conflicting_paren_entry(
    primary: CanonicalEntry,
    paren_terms: list[str],
) -> CanonicalEntry | None:
    for term in paren_terms:
        hits = _exact_lookup(term)
        if len(hits) == 1:
            other = hits[0][0]
            if other.canonical_id != primary.canonical_id:
                return other
    return None


def detect_category_from_regions(regions: list[SegmentedRegion]) -> Category | None:
    """Heuristically detect product category from extracted label text & headings."""
    combined = " ".join(r.text.lower() for r in regions)
    region_types = {r.region_type for r in regions}
    scores: dict[Category, int] = {
        "cosmetics": 0,
        "food": 0,
        "medicines": 0,
        "supplements": 0,
    }
    if "actives" in region_types:
        scores["medicines"] += 2
        scores["cosmetics"] += 1
    if "supplement_facts" in region_types:
        scores["supplements"] += 4
    if "nutrition_facts" in region_types:
        scores["food"] += 4

    for cat, keywords in _CATEGORY_KEYWORDS.items():
        for kw in keywords:
            if kw in combined:
                scores[cat] += 2

    best_cat, best_score = max(scores.items(), key=lambda pair: pair[1])
    return best_cat if best_score >= 2 else None


def identify_and_classify_regions(
    regions: list[tuple[str | None, SegmentedRegion]],
    *,
    category: Category,
) -> list[IdentifiedIngredient]:
    """Parse, identify, normalize, and role-separate all content across scan regions.

    Preserves original extracted text and reading order.
    """
    results: list[IdentifiedIngredient] = []
    seen_keys: set[tuple[str, str]] = set()
    position = 1

    # Order priority: actives -> ingredients -> supplement_facts -> nutrition_facts -> warnings -> other
    region_order = {
        "actives": 0,
        "ingredients": 1,
        "supplement_facts": 2,
        "nutrition_facts": 3,
        "warnings": 4,
        "directions": 5,
        "claims": 6,
        "noise": 7,
    }
    ordered = sorted(regions, key=lambda pair: region_order.get(pair[1].region_type, 9))

    for region_id, region in ordered:
        raw_text = region.text.strip()
        if not raw_text:
            continue

        # Warnings, directions, claims, and noise are kept verbatim as separate entries
        if region.region_type in {"warnings", "directions", "claims", "noise"}:
            dedup_key = (region.region_type, normalize_for_dedup(raw_text))
            if not dedup_key[1] or dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)
            results.append(
                identify_single_ingredient(
                    raw_text,
                    position=position,
                    category=category,
                    region_type=region.region_type,
                    ocr_confidence=region.mean_confidence,
                    source_region_id=region_id,
                )
            )
            position += 1
            continue

        cleaned = _HEADER_PREFIX_RE.sub("", raw_text).strip()
        if not cleaned:
            continue

        word_conf_map: dict[str, float] = {}
        for w in region.words:
            norm_w = normalize_for_dedup(w.text)
            if norm_w:
                word_conf_map[norm_w] = min(word_conf_map.get(norm_w, 1.0), w.confidence)

        for raw_item in _split_top_level(cleaned):
            display = re.sub(r"\s+", " ", raw_item).strip()
            if len(display) < 2 or len(display) > 200:
                continue
            dedup_key = ("item", normalize_for_dedup(display))
            if not dedup_key[1] or dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)

            tokens = [t for t in dedup_key[1].split() if t]
            if tokens:
                confs = [word_conf_map.get(t, region.mean_confidence) for t in tokens]
                item_conf = round(min(confs), 2)
            else:
                item_conf = round(region.mean_confidence, 2)

            results.append(
                identify_single_ingredient(
                    display,
                    position=position,
                    category=category,
                    region_type=region.region_type,
                    ocr_confidence=item_conf,
                    source_region_id=region_id,
                )
            )
            position += 1

    return results


def group_by_role(items: list[IdentifiedIngredient]) -> IdentificationGroups:
    groups = IdentificationGroups()
    for item in items:
        if item.role == "active":
            groups.active.append(item)
        elif item.role == "inactive":
            groups.inactive.append(item)
        elif item.role == "nutrient":
            groups.nutrients.append(item)
        elif item.role == "food_additive":
            groups.food_additives.append(item)
        elif item.role == "warning":
            groups.warnings.append(item)
        else:
            groups.other.append(item)
    return groups


def search_catalog(
    query: str,
    *,
    category: Category | None = None,
    limit: int = 20,
) -> list[CanonicalEntry]:
    """Search the curated canonical catalog by common, scientific, chemical, synonym, abbreviation, or ID."""
    norm_q = normalize_lookup_text(query)
    scored: list[tuple[int, CanonicalEntry]] = []

    for entry in CANONICAL_ENTRIES:
        if category and category not in entry.categories:
            continue
        if not norm_q:
            scored.append((1, entry))
            continue

        score = 0
        norm_name = normalize_lookup_text(entry.name)
        if norm_q == norm_name:
            score = 100
        elif norm_name.startswith(norm_q):
            score = 80
        elif norm_q in norm_name:
            score = 60

        if score < 100:
            for term in entry.all_synonyms() + list(entry.identifiers.values()):
                norm_t = normalize_lookup_text(term)
                if norm_q == norm_t:
                    score = max(score, 95)
                elif norm_t.startswith(norm_q):
                    score = max(score, 75)
                elif norm_q in norm_t:
                    score = max(score, 50)

        if score > 0:
            scored.append((score, entry))

    scored.sort(key=lambda pair: (-pair[0], pair[1].name.lower()))
    return [entry for _, entry in scored[:limit]]
