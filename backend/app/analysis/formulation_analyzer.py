from collections import Counter
from dataclasses import dataclass, field
import json
from typing import Any

from app.analysis.guardrails import collect_allowed_quantities, sanitize_claims
from app.analysis.ingredient_analyzer import IngredientAnalysisOutput
from app.analysis.llm_provider import LlmProvider
from app.core.logging import get_logger
from app.db.models.scan import ParsedIngredient
from app.retrieval.base import RetrievedPassage
from app.retrieval.rag import RagContextBuilder
from app.schemas.common import Category, ConcernLevel
from app.schemas.report import Claim, ReportFormulation, RuleResult

logger = get_logger("scanexp.formulation_analyzer")

_CONCERN_RANK: dict[ConcernLevel, int] = {
    "restricted": 4,
    "elevated": 3,
    "caution": 2,
    "none_found": 1,
    "insufficient": 0,
}

# Known evidence-based class overlaps that deserve neutral, transparent disclosure
_RELATED_CHEMICAL_CLASSES: dict[str, set[str]] = {
    "Vitamin A / retinoid derivatives": {"ing-retinol", "ing-retinyl-palmitate", "ing-retinaldehyde"},
    "Salicylate compounds": {"ing-salicylic-acid", "ing-aspirin"},
    "Vitamin B3 forms": {"ing-niacin", "ing-niacinamide"},
    "Paraben esters": {"ing-methylparaben", "ing-propylparaben", "ing-butylparaben"},
    "Magnesium salts": {"ing-magnesium-oxide", "ing-magnesium-citrate", "ing-magnesium-glycinate"},
}

_FORMULATION_SYSTEM_PROMPT = (
    "You are ScanExp's evidence-first formulation analyst. "
    "Evaluate the COMPLETE product formulation strictly from the retrieved passages and ingredient summaries. "
    "RULES:\n"
    "1. Never assume the presence of a substance automatically makes the product dangerous.\n"
    "2. Never invent quantities, concentrations, interactions, or scientific findings.\n"
    "3. Never recommend replacing a medicine with natural ingredients.\n"
    "4. Only report interactions or cumulative exposure concerns supported by exact ALLOWED_CITATIONS.\n"
    "5. Return ONLY valid JSON:\n"
    "{\n"
    '  "shortAnswer": "concise factual summary without safety scores or medical advice",\n'
    '  "cumulativeExposure": [{"text": "...", "certainty": "established|uncertain", "citationIds": ["..."]}],\n'
    '  "interactions": [{"text": "...", "certainty": "established|uncertain", "citationIds": ["..."]}],\n'
    '  "keyFindings": [{"text": "...", "certainty": "established|uncertain", "citationIds": ["..."]}],\n'
    '  "topPrecautions": [{"text": "...", "certainty": "established|uncertain", "citationIds": ["..."]}]\n'
    "}"
)


@dataclass
class FormulationAnalysisOutput:
    formulation: ReportFormulation
    short_answer: str
    overall_concern: ConcernLevel
    summary_rule_trace: list[str]
    key_findings: list[Claim]
    top_precautions: list[Claim]
    safety_notices: list[str]
    limitations: list[str]
    cited_ids: set[str] = field(default_factory=set)


async def analyze_formulation(
    *,
    category: Category,
    parsed_items: list[ParsedIngredient],
    ingredient_outputs: list[IngredientAnalysisOutput],
    all_passages: list[RetrievedPassage],
    llm: LlmProvider,
    rag_builder: RagContextBuilder,
) -> FormulationAnalysisOutput:
    """Analyze the complete formulation for duplicates, interactions, exposure, and category rules."""
    resolved_items = [i for i in parsed_items if i.status == "resolved" and i.canonical_id]
    unresolved_items = [i for i in parsed_items if i.status != "resolved" and i.role != "warning"]

    # 1. Detect exact duplicate actives / canonical substances
    canonical_counts = Counter(i.canonical_id for i in resolved_items if i.canonical_id)
    duplicated_actives: list[str] = []
    for cid, count in canonical_counts.items():
        if count > 1:
            name = next((o.report.name for o in ingredient_outputs if o.report.canonical_id == cid), cid)
            duplicated_actives.append(f"{name} (listed {count} times)")

    # 2. Detect related chemical class overlaps (transparent note, not assumed dangerous)
    present_ids = {i.canonical_id for i in resolved_items if i.canonical_id}
    class_overlaps: list[str] = []
    for group_name, members in _RELATED_CHEMICAL_CLASSES.items():
        found = sorted(present_ids & members)
        if len(found) > 1:
            names = [
                next((o.report.name for o in ingredient_outputs if o.report.canonical_id == cid), cid)
                for cid in found
            ]
            class_overlaps.append(f"{group_name}: {', '.join(names)}")

    # 3. Category-specific deterministic rule checks (transparent pass/flag/not_assessed)
    rule_results: list[RuleResult] = []
    rule_trace: list[str] = []

    if duplicated_actives:
        rule_results.append(
            RuleResult(
                rule="Duplicate ingredient check",
                result="flag",
                detail=f"Repeated substances detected: {', '.join(duplicated_actives)}.",
            )
        )
        rule_trace.append("Duplicate ingredient flag raised from exact canonical matches.")
    else:
        rule_results.append(
            RuleResult(
                rule="Duplicate ingredient check",
                result="pass",
                detail="No exact canonical substance appears more than once.",
            )
        )

    stated_count = sum(1 for i in parsed_items if i.stated_amount)
    if resolved_items and stated_count < len(resolved_items):
        rule_results.append(
            RuleResult(
                rule="Label quantity disclosure",
                result="not_assessed",
                detail=(
                    f"{stated_count} of {len(resolved_items)} resolved ingredients list an explicit amount on the label. "
                    "Missing quantities are never estimated."
                ),
            )
        )
    elif resolved_items:
        rule_results.append(
            RuleResult(
                rule="Label quantity disclosure",
                result="pass",
                detail="All resolved ingredients show a printed amount on the label.",
            )
        )

    reg_count = sum(1 for p in all_passages if p.source_kind == "regulatory")
    rule_results.append(
        RuleResult(
            rule="Regulatory source coverage",
            result="pass" if reg_count > 0 else "not_assessed",
            detail=(
                f"{reg_count} regulatory passage(s) retrieved."
                if reg_count > 0
                else "No regulatory passages were retrieved; regulatory limits could not be assessed."
            ),
        )
    )

    if unresolved_items:
        rule_results.append(
            RuleResult(
                rule="Ingredient identity completeness",
                result="flag",
                detail=f"{len(unresolved_items)} item(s) could not be conclusively identified and are reported as data gaps.",
            )
        )
    else:
        rule_results.append(
            RuleResult(
                rule="Ingredient identity completeness",
                result="pass",
                detail="Every parsed ingredient item was resolved to a canonical identity.",
            )
        )

    if category == "medicines":
        rule_results.append(
            RuleResult(
                rule="Medicine safety boundary",
                result="pass",
                detail="No dosing advice or natural-ingredient substitutions are generated for medicines.",
            )
        )

    if class_overlaps:
        rule_results.append(
            RuleResult(
                rule="Related chemical class overlap",
                result="flag",
                detail=(
                    "Multiple distinct compounds from the same chemical family appear: "
                    + "; ".join(class_overlaps)
                    + ". Cumulative exposure depends on actual concentrations, which are not estimated."
                ),
            )
        )
        rule_trace.append("Flagged related chemical-class overlap for cumulative exposure review.")

    # 4. LLM-assisted or strictly evidence-only formulation synthesis
    rag = rag_builder.build_context(
        all_passages,
        query_text=f"{category} formulation interactions cumulative exposure warnings",
        max_passages=16,
    )
    allowed_quantities = collect_allowed_quantities(
        *(i.raw_text for i in parsed_items),
        *(p.excerpt for p in all_passages),
    )

    cumulative_exposure: list[Claim] = []
    interactions: list[Claim] = []
    key_findings: list[Claim] = []
    top_precautions: list[Claim] = []
    limitations: list[str] = [
        "Presence of an ingredient alone does not mean a product is safe or unsafe for an individual.",
        "Missing quantities and missing scientific sources are reported as data gaps, never estimated or fabricated.",
    ]

    llm_data: dict[str, Any] = {}
    if llm.is_configured and all_passages:
        user_prompt = json.dumps(
            {
                "category": category,
                "ingredients": [
                    {
                        "name": o.report.name,
                        "position": o.report.position,
                        "concernLevel": o.report.concern_level,
                        "evidenceGrade": o.report.evidence.grade,
                    }
                    for o in ingredient_outputs
                ],
                "duplicatedActives": duplicated_actives,
                "classOverlaps": class_overlaps,
                "retrievedEvidence": rag.context_text,
            },
            ensure_ascii=False,
        )
        try:
            llm_data = await llm.generate_json(
                system_prompt=_FORMULATION_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                temperature=0.0,
            )
        except Exception as exc:
            logger.warning(
                "LLM formulation synthesis failed; falling back to evidence_only",
                extra={"fields": {"error": exc.__class__.__name__}},
            )
            limitations.append("LLM synthesis was unavailable; formulation summary uses verified evidence passages directly.")

    if llm_data:
        cumulative_exposure, n1 = sanitize_claims(
            llm_data.get("cumulativeExposure"),
            id_prefix="form-exp",
            allowed_citation_ids=rag.allowed_citation_ids,
            allowed_quantities=allowed_quantities,
            category=category,
            facet_name="exposure",
        )
        interactions, n2 = sanitize_claims(
            llm_data.get("interactions"),
            id_prefix="form-int",
            allowed_citation_ids=rag.allowed_citation_ids,
            allowed_quantities=allowed_quantities,
            category=category,
            facet_name="interactions",
        )
        key_findings, n3 = sanitize_claims(
            llm_data.get("keyFindings"),
            id_prefix="sum-kf",
            allowed_citation_ids=rag.allowed_citation_ids,
            allowed_quantities=allowed_quantities,
            category=category,
            facet_name="keyFindings",
        )
        top_precautions, n4 = sanitize_claims(
            llm_data.get("topPrecautions"),
            id_prefix="sum-prec",
            allowed_citation_ids=rag.allowed_citation_ids,
            allowed_quantities=allowed_quantities,
            category=category,
            facet_name="precautions",
        )
        limitations.extend(dict.fromkeys([*n1, *n2, *n3, *n4]))
    else:
        # Aggregate verified cited claims strictly from per-ingredient outputs
        for out in ingredient_outputs:
            for c in out.report.facets.interactions:
                interactions.append(c)
            for c in out.report.facets.exposure:
                cumulative_exposure.append(c)
            for c in out.report.facets.precautions[:1]:
                top_precautions.append(c)
        for out in ingredient_outputs[:4]:
            first_claim = (
                out.report.facets.precautions[:1]
                or out.report.facets.toxicity[:1]
                or out.report.facets.exposure[:1]
                or out.report.facets.benefits[:1]
            )
            key_findings.extend(first_claim)

    if not interactions:
        limitations.append(
            "No evidence-backed interaction passages were retrieved between these ingredients. "
            "Absence of retrieved interaction data does not mean no interactions exist."
        )
    if not cumulative_exposure:
        limitations.append(
            "Insufficient evidence or missing concentration disclosures to assess cumulative exposure."
        )

    # 5. Derive overall concern transparently (highest non-insufficient level, else insufficient)
    levels = [o.report.concern_level for o in ingredient_outputs]
    if levels:
        overall_concern = max(levels, key=lambda lv: _CONCERN_RANK[lv])
    else:
        overall_concern = "insufficient"

    summary_trace = [
        f"Evaluated {len(ingredient_outputs)} extracted item(s) under '{category}' rules.",
        f"Highest retrieved finding level: '{overall_concern}' (not a product safety score).",
        f"Total verified passages available: {len(all_passages)}.",
    ]

    if llm_data.get("shortAnswer"):
        short_answer = str(llm_data["shortAnswer"]).strip()[:500]
    elif all_passages:
        short_answer = (
            f"Analysed {len(ingredient_outputs)} item(s) using {len(all_passages)} retrieved passage(s). "
            f"Highest finding level is '{overall_concern.replace('_', ' ')}'. "
            "Review cited evidence and explicit data gaps below; presence of a substance alone does not indicate danger."
        )
    else:
        short_answer = (
            f"Analysed {len(ingredient_outputs)} item(s), but insufficient scientific or regulatory evidence "
            "was retrieved to draw conclusions. All unverified items are listed clearly as data gaps."
        )

    safety_notices: list[str] = [
        "Informational only — not medical advice. Consult a qualified clinician or pharmacist for personal health decisions."
    ]
    if category == "medicines":
        safety_notices.append(
            "ScanExp never recommends stopping, dosing, or replacing medicines with natural or herbal ingredients."
        )

    cited_ids: set[str] = set()
    for grp in (cumulative_exposure, interactions, key_findings, top_precautions):
        for c in grp:
            cited_ids.update(c.citation_ids)

    formulation = ReportFormulation(
        cumulative_exposure=cumulative_exposure,
        duplicated_actives=duplicated_actives,
        interactions=interactions,
        rule_results=rule_results,
        rule_trace=rule_trace,
    )
    return FormulationAnalysisOutput(
        formulation=formulation,
        short_answer=short_answer,
        overall_concern=overall_concern,
        summary_rule_trace=summary_trace,
        key_findings=key_findings[:6],
        top_precautions=top_precautions[:6],
        safety_notices=safety_notices,
        limitations=list(dict.fromkeys(limitations)),
        cited_ids=cited_ids,
    )
