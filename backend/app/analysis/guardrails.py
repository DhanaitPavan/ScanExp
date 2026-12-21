import re
from typing import Any

from app.retrieval.rag import RagContextBuilder
from app.schemas.common import Category, ClaimCertainty
from app.schemas.report import Claim

# Detects medicine-substitution / natural-replacement advice (strictly prohibited)
_MEDICINE_REPLACEMENT_RE = re.compile(
    r"\b(?:replace|substitute|swap(?:\s+out)?|stop\s+taking|switch\s+from|instead\s+of|alternative\s+to)\b"
    r".{0,60}"
    r"\b(?:medicine|medication|drug|prescription|tablet|pill|treatment|natural|herbal|botanical|supplement|home\s+remedy)\b",
    re.I,
)
_NATURAL_REPLACE_RE = re.compile(
    r"\b(?:natural|herbal|botanical|home\s+remedy|plant[- ]based)\b.{0,50}\b(?:instead\s+of|replaces?|substitutes?\s+for)\b",
    re.I,
)

# Detects numeric quantity claims (e.g., 5%, 200 mg, 50 mcg, 1000 IU) for anti-fabrication verification
_QUANTITY_RE = re.compile(r"\b(\d+(?:[.,]\d+)?)\s*(%|mg|mcg|µg|ug|g|iu|ml|kcal)(?![a-z])", re.I)

# Detects overly absolute safety/danger wording that violates evidence-first framing
_ABSOLUTE_DANGER_RE = re.compile(
    r"\b(?:automatically\s+dangerous|definitely\s+toxic|guaranteed\s+safe|100%\s+safe|completely\s+harmless|always\s+unsafe|causes\s+cancer)\b",
    re.I,
)

# Detects dosing / diagnosis / stopping medicine questions for follow-up refusal
_MEDICAL_ADVICE_QUESTION_RE = re.compile(
    r"\b(?:what\s+dose|how\s+much\s+should\s+i\s+take|should\s+i\s+stop|can\s+i\s+replace\b.{0,30}\b(?:medicine|drug|medication|prescription)|substitute\b.{0,30}\bnatural|diagnose|treat\s+my|cure\s+my)\b",
    re.I,
)


def _normalize_qty(match: re.Match[str]) -> str:
    num = match.group(1).replace(",", ".")
    unit = match.group(2).lower()
    if unit == "ug":
        unit = "µg"
    return f"{num}{unit}"


def collect_allowed_quantities(*texts: str) -> set[str]:
    """Extract every quantity token actually present in source label text or retrieved passages."""
    allowed: set[str] = set()
    for text in texts:
        for match in _QUANTITY_RE.finditer(text or ""):
            allowed.add(_normalize_qty(match))
    return allowed


def has_invented_quantity(claim_text: str, allowed_quantities: set[str]) -> list[str]:
    """Return any quantities appearing in a claim that were not grounded in label or source text."""
    invented: list[str] = []
    for match in _QUANTITY_RE.finditer(claim_text or ""):
        token = _normalize_qty(match)
        if token not in allowed_quantities:
            invented.append(match.group(0).strip())
    return invented


def is_medicine_replacement_claim(text: str, category: Category) -> bool:
    if _NATURAL_REPLACE_RE.search(text):
        return True
    if _MEDICINE_REPLACEMENT_RE.search(text):
        if category == "medicines" or re.search(r"\b(?:medicine|medication|drug|prescription)\b", text, re.I):
            return True
    return False


def is_prohibited_medical_question(question: str) -> tuple[bool, str | None]:
    if _MEDICAL_ADVICE_QUESTION_RE.search(question or ""):
        return (
            True,
            "ScanExp provides informational ingredient evidence only and cannot advise on dosing, "
            "stopping medicines, diagnosing conditions, or replacing medicines with natural ingredients. "
            "Please consult a pharmacist or licensed clinician.",
        )
    return False, None


def sanitize_claims(
    raw_claims: list[dict[str, Any]] | None,
    *,
    id_prefix: str,
    allowed_citation_ids: list[str],
    allowed_quantities: set[str],
    category: Category,
    facet_name: str,
) -> tuple[list[Claim], list[str]]:
    """Validate LLM-generated claims against citations, anti-fabrication, and safety guardrails.

    Returns (validated_claims, guardrail_notes).
    """
    if not raw_claims:
        return [], []

    validated: list[Claim] = []
    notes: list[str] = []

    for idx, item in enumerate(raw_claims, start=1):
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or "").strip()
        if not text:
            continue

        # 1. Never recommend replacing medicine with natural ingredients
        if facet_name == "alternatives" and (category == "medicines" or is_medicine_replacement_claim(text, category)):
            notes.append(
                f"Blocked an alternative suggestion for '{facet_name}' because ScanExp never recommends replacing medicines with natural ingredients."
            )
            continue
        if is_medicine_replacement_claim(text, category):
            notes.append("Blocked a claim that suggested replacing or substituting a medicine.")
            continue

        # 2. Validate every citation ID strictly against the retrieved RAG passage set
        claimed_ids = [str(cid).strip() for cid in (item.get("citationIds") or item.get("citation_ids") or []) if cid]
        valid_ids, invalid_ids = RagContextBuilder.validate_citations(claimed_ids, allowed_citation_ids)
        if invalid_ids:
            notes.append(f"Removed unsupported citation ID(s): {', '.join(invalid_ids)}.")
        if not valid_ids:
            # Drop any factual claim lacking verified source backing (never invent findings)
            notes.append(f"Dropped uncited claim in '{facet_name}' because no retrieved passage supported it.")
            continue

        # 3. Anti-fabrication check: reject claims containing invented numeric quantities
        invented = has_invented_quantity(text, allowed_quantities)
        if invented:
            notes.append(
                f"Dropped claim in '{facet_name}' containing ungrounded quantity ({', '.join(invented)})."
            )
            continue

        # 4. Soften overly absolute wording
        if _ABSOLUTE_DANGER_RE.search(text):
            notes.append(f"Filtered absolute safety/danger claim in '{facet_name}'.")
            continue

        raw_certainty = str(item.get("certainty") or "uncertain").strip().lower()
        certainty: ClaimCertainty = "established" if raw_certainty == "established" else "uncertain"

        validated.append(
            Claim(
                id=f"{id_prefix}-{idx}",
                text=text,
                certainty=certainty,
                citation_ids=valid_ids,
            )
        )

    return validated, notes
