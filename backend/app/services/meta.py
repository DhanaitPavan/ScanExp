from app.schemas.knowledge import CategoryMeta, EvidenceGradeMeta

CATEGORY_METADATA: list[CategoryMeta] = [
    CategoryMeta(
        id="cosmetics",
        label="Cosmetics & skincare",
        description="Leave-on and rinse-off personal care and cosmetic formulations.",
        exposure_model="Topical · leave-on vs rinse-off",
        disclaimer="Concentrations are rarely printed, so exposure is assessed relative to label order only.",
    ),
    CategoryMeta(
        id="food",
        label="Grocery & packaged food",
        description="Packaged foods, beverages, and dietary additives.",
        exposure_model="Oral · per serving and daily diet",
        disclaimer="Daily intake values are reference values, not personal limits.",
    ),
    CategoryMeta(
        id="medicines",
        label="Medicines & medical products",
        description="Over-the-counter and prescription medicines and topical medical products.",
        exposure_model="Route-specific · strength per unit",
        disclaimer="ScanExp never advises on dosing, stopping or substituting medicines. Ask a pharmacist or doctor.",
    ),
    CategoryMeta(
        id="supplements",
        label="Gym & fitness supplements",
        description="Pre-workout powders, proteins, vitamins, and dietary supplements.",
        exposure_model="Oral · daily dose vs upper limits",
        disclaimer="Proprietary blends may hide individual amounts. Check interactions with any medicines you take.",
    ),
    CategoryMeta(
        id="other",
        label="Other consumer products",
        description="Household cleaners, sprays, and other consumer chemical products.",
        exposure_model="Dermal, inhalation or incidental contact",
        disclaimer="Hazard statements on the label take priority. Not for ingestion unless stated.",
    ),
]

EVIDENCE_GRADE_METADATA: list[EvidenceGradeMeta] = [
    EvidenceGradeMeta(
        grade="high",
        label="High",
        description="Regulatory risk assessments, systematic reviews or official monographs with consistent findings.",
    ),
    EvidenceGradeMeta(
        grade="moderate",
        label="Moderate",
        description="Randomised controlled trials or official labels, possibly downgraded for indirectness.",
    ),
    EvidenceGradeMeta(
        grade="low",
        label="Low",
        description="Cohort or case-control studies and authoritative fact sheets.",
    ),
    EvidenceGradeMeta(
        grade="very_low",
        label="Very low",
        description="Animal or in vitro studies, case reports or expert opinion.",
    ),
    EvidenceGradeMeta(
        grade="insufficient",
        label="Insufficient",
        description="No retrievable evidence. Stated as a data gap, never filled in.",
    ),
]
