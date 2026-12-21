from dataclasses import dataclass, field
from difflib import SequenceMatcher
import re

from app.pipeline.ocr_engine import OcrLineResult, OcrWordResult
from app.schemas.common import RegionType

# Section header patterns matching ScanExp RegionType contract
_SECTION_PATTERNS: list[tuple[RegionType, re.Pattern[str]]] = [
    ("actives", re.compile(r"^\s*active\s+ingredients?\b", re.I)),
    ("ingredients", re.compile(r"^\s*(?:other\s+)?ingredients?(?:\s+list)?\s*[:\-]?", re.I)),
    ("supplement_facts", re.compile(r"^\s*supplement\s+facts\b", re.I)),
    ("nutrition_facts", re.compile(r"^\s*nutrition(?:al)?\s+(?:facts|information)\b", re.I)),
    ("warnings", re.compile(r"^\s*(?:warnings?|cautions?|allergen(?:s|\s+info(?:rmation)?)?|safety\s+info)\b", re.I)),
    ("directions", re.compile(r"^\s*(?:directions?|how\s+to\s+use|usage|suggested\s+use|dosage)\b", re.I)),
    ("claims", re.compile(r"^\s*(?:benefits?|features?|free\s+from|claims?|paraben[- ]free|dermatologist[- ]tested)\b", re.I)),
]

_HEADER_PREFIX_RE = re.compile(
    r"^\s*(?:active\s+ingredients?|other\s+ingredients?|ingredients?(?:\s+list)?|supplement\s+facts|nutrition(?:al)?\s+(?:facts|information)|warnings?|cautions?|directions?|suggested\s+use)\s*[:\-]?\s*",
    re.I,
)

# Common OCR character/punctuation errors seen on curved or glossy product packaging
_OCR_TYPO_REPLACEMENTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\blod[il1]zed\b", re.I), "Iodized"),
    (re.compile(r"\b[i1]odlzed\b", re.I), "Iodized"),
    (re.compile(r"\bAn[il1]fic[il1]al\b", re.I), "Artificial"),
    (re.compile(r"\bArt[il1]fic[il1]al\b", re.I), "Artificial"),
    (re.compile(r"\bF[l1]avour[il1]ng\b", re.I), "Flavouring"),
    (re.compile(r"\bCo[l1]ours\b", re.I), "Colours"),
    (re.compile(r"\bSynthet[il1]c\b", re.I), "Synthetic"),
    (re.compile(r"\bMa[il1]ze\b", re.I), "Maize"),
    # Fix missing comma / misread 't' or '?' or ';' after closing parenthesis or word
    (re.compile(r"\)\s*[t;?]+\s*(?=[A-Z])"), "), "),
    (re.compile(r"\s*[,;]+\s*[;,]+\s*"), ", "),
    (re.compile(r"\?\s*(?=[A-Z])"), ", "),
    # Strip stray OCR packaging noise tokens
    (re.compile(r"\b(?:Dist\.?\s*-?\s*[A-Za-z]{0,4}|LICENSE|WEIK|Sen[^\s]*sjze)\b", re.I), " "),
    (re.compile(r"\([A-Z]\)\s*"), " "),
    (re.compile(r""), ""),
)


def clean_ocr_label_text(text: str) -> str:
    """Apply conservative deterministic cleanup for common OCR noise without inventing ingredients."""
    cleaned = text
    for pattern, repl in _OCR_TYPO_REPLACEMENTS:
        cleaned = pattern.sub(repl, cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    cleaned = re.sub(r"\s+,", ",", cleaned)
    cleaned = re.sub(r",\s*,+", ", ", cleaned)
    cleaned = re.sub(r"\bINS\s+(\d{3,4}[a-z]?)\s*,\s*(?:[a-z]\s+)?INS\b", r"INS \1, INS", cleaned, flags=re.I)
    return cleaned.strip(" ,;")


@dataclass
class SegmentedRegion:
    image_id: str | None
    region_type: RegionType
    text: str
    mean_confidence: float
    words: list[OcrWordResult] = field(default_factory=list)


@dataclass
class ParsedIngredientItem:
    position: int
    raw_text: str
    confidence: float
    status: str  # 'uncertain' | 'unresolved'


def normalize_for_dedup(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def is_duplicate_line(candidate: str, seen_normalized: list[str], threshold: float = 0.88) -> bool:
    """Detect exact or near-duplicate lines across overlapping label photos."""
    norm = normalize_for_dedup(candidate)
    if not norm:
        return True
    for existing in seen_normalized:
        if norm == existing:
            return True
        if len(norm) >= 16 and len(existing) >= 16:
            if SequenceMatcher(None, norm, existing).ratio() >= threshold:
                return True
    return False


def detect_region_type(line_text: str, current: RegionType) -> RegionType:
    for region_type, pattern in _SECTION_PATTERNS:
        if pattern.search(line_text):
            return region_type
    return current


def segment_lines_with_dedup(
    image_lines: list[tuple[str | None, list[OcrLineResult]]],
) -> tuple[list[SegmentedRegion], int]:
    """Group extracted lines into semantic regions while preserving original text & order.

    Returns (regions, deduplicated_line_count).
    """
    regions: list[SegmentedRegion] = []
    seen_lines: list[str] = []
    dedup_count = 0

    for image_id, lines in image_lines:
        current_type: RegionType = "noise"
        grouped: list[tuple[RegionType, list[OcrWordResult], list[str]]] = []

        for line in lines:
            raw_line = line.text.strip()
            if not raw_line:
                continue

            if is_duplicate_line(raw_line, seen_lines):
                dedup_count += 1
                continue

            seen_lines.append(normalize_for_dedup(raw_line))
            next_type = detect_region_type(raw_line, current_type)

            # If no heading appeared yet, classify obvious comma-separated ingredient lists as 'ingredients'
            if next_type == "noise" and raw_line.count(",") >= 2 and len(raw_line) >= 18:
                next_type = "ingredients"

            if grouped and grouped[-1][0] == next_type:
                grouped[-1][1].extend(line.words)
                grouped[-1][2].append(raw_line)
            else:
                grouped.append((next_type, list(line.words), [raw_line]))
            current_type = next_type

        for region_type, words, texts in grouped:
            full_text = " ".join(texts).strip()
            if not full_text:
                continue
            mean_conf = (
                round(sum(w.confidence for w in words) / len(words), 2)
                if words
                else 0.0
            )
            regions.append(
                SegmentedRegion(
                    image_id=image_id,
                    region_type=region_type,
                    text=full_text,
                    mean_confidence=mean_conf,
                    words=words,
                )
            )

    return regions, dedup_count


def _split_top_level(text: str) -> list[str]:
    """Split ingredient text by commas/semicolons without breaking parenthetical notes."""
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in text:
        if ch in "([":
            depth += 1
            buf.append(ch)
        elif ch in ")]":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch in ",;\n" and depth == 0:
            item = "".join(buf).strip(" .:-•*")
            if item:
                parts.append(item)
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip(" .:-•*")
    if tail:
        parts.append(tail)
    return parts


def parse_ingredients_from_regions(regions: list[SegmentedRegion]) -> list[ParsedIngredientItem]:
    """Parse ordered ingredient entries from ingredient/active/supplement regions.

    Never invents or corrects spelling automatically; leaves canonical matching for the
    scientific knowledge base phase and flags low-confidence entries honestly.
    """
    relevant = [r for r in regions if r.region_type in {"ingredients", "actives", "supplement_facts"}]
    if not relevant:
        return []

    seen_keys: set[str] = set()
    items: list[ParsedIngredientItem] = []
    position = 1

    for region in relevant:
        cleaned = _HEADER_PREFIX_RE.sub("", region.text).strip()
        # Drop trailing sentences like "Contains:" or "May contain" handled separately if glued
        if not cleaned:
            continue

        # Map lowercase word tokens to minimum confidence in this region
        word_conf_map: dict[str, float] = {}
        for w in region.words:
            norm_w = normalize_for_dedup(w.text)
            if norm_w:
                word_conf_map[norm_w] = min(word_conf_map.get(norm_w, 1.0), w.confidence)

        for raw_item in _split_top_level(cleaned):
            display = re.sub(r"\s+", " ", raw_item).strip()
            if len(display) < 2 or len(display) > 200:
                continue
            dedup_key = normalize_for_dedup(display)
            if not dedup_key or dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)

            tokens = [t for t in dedup_key.split() if t]
            if tokens:
                confs = [word_conf_map.get(t, region.mean_confidence) for t in tokens]
                confidence = round(min(confs), 2)
            else:
                confidence = round(region.mean_confidence, 2)

            status = "uncertain" if confidence < 0.80 else "unresolved"
            items.append(
                ParsedIngredientItem(
                    position=position,
                    raw_text=display,
                    confidence=confidence,
                    status=status,
                )
            )
            position += 1

    return items
