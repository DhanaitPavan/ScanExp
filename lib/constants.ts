import type { Category, ConcernLevel, EvidenceGrade, StreamStage, TextRegion } from './api/types'

export const CATEGORY_META: Record<
  Category,
  { label: string; short: string; exposure: string; lens: string; disclaimer: string }
> = {
  cosmetics: {
    label: 'Cosmetics & skincare',
    short: 'Cosmetics',
    exposure: 'Topical · leave-on vs rinse-off',
    lens: 'Regulatory concentration limits, safety-committee opinions',
    disclaimer: 'Concentrations are rarely printed, so exposure is assessed relative to label order only.',
  },
  food: {
    label: 'Grocery & packaged food',
    short: 'Food',
    exposure: 'Oral · per serving and daily diet',
    lens: 'Acceptable daily intake, additive authorisations',
    disclaimer: 'Daily intake values are reference values, not personal limits.',
  },
  medicines: {
    label: 'Medicines & medical products',
    short: 'Medicines',
    exposure: 'Route-specific · strength per unit',
    lens: 'Official labelling, interaction data',
    disclaimer: 'ScanExp never advises on dosing, stopping or substituting medicines. Ask a pharmacist or doctor.',
  },
  supplements: {
    label: 'Gym & fitness supplements',
    short: 'Supplements',
    exposure: 'Oral · daily dose vs upper limits',
    lens: 'Tolerable upper intake levels, regulator warnings',
    disclaimer: 'Proprietary blends may hide individual amounts. Check interactions with any medicines you take.',
  },
  other: {
    label: 'Other consumer products',
    short: 'Other',
    exposure: 'Dermal, inhalation or incidental contact',
    lens: 'Hazard classifications and registrations',
    disclaimer: 'Hazard statements on the label take priority. Not for ingestion unless stated.',
  },
}

export const CATEGORIES = Object.keys(CATEGORY_META) as Category[]

export const REGION_LABELS: Record<TextRegion['regionType'], string> = {
  ingredients: 'Ingredients',
  actives: 'Active ingredients',
  supplement_facts: 'Supplement facts',
  nutrition_facts: 'Nutrition facts',
  warnings: 'Warnings',
  directions: 'Directions',
  claims: 'Marketing claims (ignored)',
  noise: 'Other text',
}

export const EVIDENCE_GRADE_META: Record<EvidenceGrade, { label: string; level: number; description: string }> = {
  high: {
    label: 'High',
    level: 4,
    description: 'Regulatory risk assessments, systematic reviews or official monographs with consistent findings.',
  },
  moderate: {
    label: 'Moderate',
    level: 3,
    description: 'Randomised controlled trials or official labels, possibly downgraded for indirectness.',
  },
  low: {
    label: 'Low',
    level: 2,
    description: 'Cohort or case-control studies and authoritative fact sheets.',
  },
  very_low: {
    label: 'Very low',
    level: 1,
    description: 'Animal or in vitro studies, case reports or expert opinion.',
  },
  insufficient: {
    label: 'Insufficient',
    level: 0,
    description: 'No retrievable evidence. Stated as a data gap, never filled in.',
  },
}

export const CONCERN_META: Record<
  ConcernLevel,
  { label: string; description: string; tone: 'destructive' | 'warning' | 'primary' | 'muted'; rank: number }
> = {
  restricted: {
    label: 'Restricted or prohibited',
    description: 'Matches a prohibited or over-limit rule for this category and jurisdiction.',
    tone: 'destructive',
    rank: 4,
  },
  elevated: {
    label: 'Elevated concern',
    description: 'Tier 1 or 2 evidence of harm at plausible exposure, or a hazard relevant to the route.',
    tone: 'destructive',
    rank: 3,
  },
  caution: {
    label: 'Use with caution',
    description: 'Context-dependent concern: allergen, sensitiser, interaction or specific population.',
    tone: 'warning',
    rank: 2,
  },
  none_found: {
    label: 'No notable concern found',
    description: 'Evidence was retrieved and no concern was flagged. This is not the same as "safe".',
    tone: 'primary',
    rank: 1,
  },
  insufficient: {
    label: 'Insufficient data',
    description: 'Little or no usable evidence, or the ingredient could not be resolved.',
    tone: 'muted',
    rank: 0,
  },
}

export const STREAM_STAGES: { id: StreamStage; label: string }[] = [
  { id: 'uploading', label: 'Uploading images' },
  { id: 'reading', label: 'Reading label text' },
  { id: 'identifying', label: 'Identifying ingredients' },
  { id: 'retrieving', label: 'Retrieving evidence' },
  { id: 'analysing', label: 'Analysing formulation' },
  { id: 'writing', label: 'Writing cited report' },
]

export const FACET_LABELS = {
  benefits: 'Potential benefits',
  sideEffects: 'Side effects & health concerns',
  toxicity: 'Toxicity',
  exposure: 'Exposure considerations',
  interactions: 'Known interactions',
  naturalSources: 'Natural sources',
  alternatives: 'Evidence-supported alternatives',
  precautions: 'Contraindications & precautions',
} as const
