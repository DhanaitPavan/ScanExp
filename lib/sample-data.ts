/**
 * SAMPLE DATA — for interface preview only.
 * Every ingredient, finding and reference below is fictional. Nothing here is a real
 * health claim. When NEXT_PUBLIC_API_BASE_URL is set, the app reads from the backend instead.
 */
import type {
  IngredientDetail,
  IngredientReport,
  ParsedIngredient,
  Reference,
  Report,
  ScanDetail,
  ScanSummary,
  TextRegion,
  UserProfile,
} from './api/types'

export const SAMPLE_SCAN_ID = 'sample-001'

export const sampleScans: ScanSummary[] = [
  {
    id: 'sample-001',
    title: 'Leave-on face cream',
    category: 'cosmetics',
    createdAt: '2026-12-18T09:42:00Z',
    status: 'complete',
    imageCount: 3,
    ingredientCount: 7,
    unresolvedCount: 1,
    overallConcern: 'caution',
  },
  {
    id: 'sample-002',
    title: 'Pre-workout powder, citrus',
    category: 'supplements',
    createdAt: '2026-12-17T18:05:00Z',
    status: 'complete',
    imageCount: 2,
    ingredientCount: 12,
    unresolvedCount: 2,
    overallConcern: 'elevated',
  },
  {
    id: 'sample-003',
    title: 'Oat granola bar',
    category: 'food',
    createdAt: '2026-12-16T12:20:00Z',
    status: 'complete',
    imageCount: 2,
    ingredientCount: 15,
    unresolvedCount: 0,
    overallConcern: 'none_found',
  },
  {
    id: 'sample-004',
    title: 'Cough syrup, 100 ml',
    category: 'medicines',
    createdAt: '2026-12-15T21:11:00Z',
    status: 'needs_input',
    imageCount: 1,
    ingredientCount: 9,
    unresolvedCount: 3,
    overallConcern: null,
  },
  {
    id: 'sample-005',
    title: 'Multi-surface cleaning spray',
    category: 'other',
    createdAt: '2026-12-13T08:30:00Z',
    status: 'complete',
    imageCount: 2,
    ingredientCount: 8,
    unresolvedCount: 0,
    overallConcern: 'caution',
  },
  {
    id: 'sample-006',
    title: 'Mineral sunscreen lotion',
    category: 'cosmetics',
    createdAt: '2026-12-11T16:48:00Z',
    status: 'complete',
    imageCount: 3,
    ingredientCount: 18,
    unresolvedCount: 1,
    overallConcern: 'none_found',
  },
  {
    id: 'sample-007',
    title: 'Whey protein, vanilla',
    category: 'supplements',
    createdAt: '2026-12-08T10:02:00Z',
    status: 'complete',
    imageCount: 2,
    ingredientCount: 11,
    unresolvedCount: 0,
    overallConcern: 'insufficient',
  },
  {
    id: 'sample-008',
    title: 'Tomato pasta sauce',
    category: 'food',
    createdAt: '2026-12-04T19:37:00Z',
    status: 'failed',
    imageCount: 1,
    ingredientCount: 0,
    unresolvedCount: 0,
    overallConcern: null,
  },
]

export const sampleWeeklyActivity = [
  { week: 'Oct 26', scans: 2 },
  { week: 'Nov 02', scans: 4 },
  { week: 'Nov 09', scans: 3 },
  { week: 'Nov 16', scans: 6 },
  { week: 'Nov 23', scans: 5 },
  { week: 'Nov 30', scans: 7 },
  { week: 'Dec 07', scans: 4 },
  { week: 'Dec 14', scans: 8 },
]

export const sampleReferences: Reference[] = [
  {
    citationId: 'SR-001',
    source: 'Sample Regulatory Opinion',
    title: 'Illustrative opinion on Velarine in leave-on products',
    identifier: 'SAMPLE-OPN-0142',
    date: '2025-06-12',
    excerpt:
      'Sample passage: The committee considered Velarine at the concentrations typically used in leave-on products and identified no concern for the general population.',
    studyType: 'Regulatory risk assessment',
    evidenceGrade: 'high',
  },
  {
    citationId: 'SR-002',
    source: 'Sample Clinical Journal',
    title: 'Illustrative randomised trial of Velarine humectant creams',
    identifier: 'SAMPLE-DOI-10.0000/scx.0218',
    date: '2024-02-03',
    excerpt:
      'Sample passage: Participants applying a cream containing Velarine twice daily showed improved skin hydration measurements versus vehicle over four weeks (n = 64).',
    studyType: 'Randomised controlled trial',
    evidenceGrade: 'moderate',
  },
  {
    citationId: 'SR-003',
    source: 'Sample Dermatology Review',
    title: 'Illustrative review of Tessic acid exfoliants',
    identifier: 'SAMPLE-DOI-10.0000/scx.0331',
    date: '2023-11-20',
    excerpt:
      'Sample passage: Tessic acid at 2% or more was associated with increased sensitivity to UV exposure; daily sun protection was advised during use.',
    studyType: 'Systematic review',
    evidenceGrade: 'moderate',
  },
  {
    citationId: 'SR-004',
    source: 'Sample Regulatory Annex',
    title: 'Illustrative preservative concentration limits',
    identifier: 'SAMPLE-ANX-V-57',
    date: '2025-01-01',
    excerpt:
      'Sample passage: Mirolate sodium is permitted as a preservative up to a maximum concentration of 0.5% in ready-for-use preparations.',
    studyType: 'Regulatory limit',
    evidenceGrade: 'high',
  },
  {
    citationId: 'SR-005',
    source: 'Sample Contact Dermatitis Registry',
    title: 'Illustrative patch-test data on Mirolate sodium',
    identifier: 'SAMPLE-REG-2207',
    date: '2022-09-14',
    excerpt:
      'Sample passage: Positive patch-test reactions to Mirolate sodium were observed in a small proportion of tested patients with existing dermatitis.',
    studyType: 'Cohort study',
    evidenceGrade: 'low',
  },
  {
    citationId: 'SR-006',
    source: 'Sample Botanical Monograph',
    title: 'Illustrative monograph on Fennex root',
    identifier: 'SAMPLE-MON-0091',
    date: '2021-04-30',
    excerpt:
      'Sample passage: Topical data for Fennex root extract are limited to in vitro antioxidant assays. No human dermal safety studies were identified.',
    studyType: 'In vitro study',
    evidenceGrade: 'very_low',
  },
  {
    citationId: 'SR-007',
    source: 'Sample Fragrance Allergen List',
    title: 'Illustrative list of labelled fragrance allergens',
    identifier: 'SAMPLE-LIST-FA-26',
    date: '2025-03-18',
    excerpt:
      'Sample passage: Fragrance blends may contain allergens that must be individually labelled above set thresholds in leave-on products.',
    studyType: 'Regulatory list',
    evidenceGrade: 'high',
  },
  {
    citationId: 'SR-008',
    source: 'Sample Cosmetic Ingredient Review',
    title: 'Illustrative assessment of Corvanol glycerate',
    identifier: 'SAMPLE-CIR-0457',
    date: '2023-07-09',
    excerpt:
      'Sample passage: Corvanol glycerate is used as an emollient; available irritation data at reported use concentrations were limited but did not indicate concern.',
    studyType: 'Expert panel review',
    evidenceGrade: 'low',
  },
]

const emptyFacets = {
  benefits: [],
  sideEffects: [],
  toxicity: [],
  exposure: [],
  interactions: [],
  naturalSources: [],
  alternatives: [],
  precautions: [],
}

export const sampleIngredientReports: IngredientReport[] = [
  {
    canonicalId: 'ing-velarine',
    name: 'Velarine',
    synonyms: ['Velarin', 'Hydro-velarine'],
    identifiers: { inci: 'VELARINE', cas: '0000-00-1' },
    functions: ['Humectant', 'Skin conditioning'],
    position: 1,
    concernLevel: 'none_found',
    ruleTrace: ['No category limit matched', 'No allergen list match', 'Tier 1 evidence retrieved, no harm flagged'],
    evidence: { grade: 'high', studyTypes: ['Regulatory risk assessment', 'RCT'], confidence: 'Consistent across 2 sources' },
    facets: {
      ...emptyFacets,
      benefits: [
        {
          id: 'c-v-1',
          text: 'Improved skin hydration measurements versus vehicle over four weeks in one controlled trial.',
          certainty: 'established',
          citationIds: ['SR-002'],
        },
      ],
      toxicity: [
        {
          id: 'c-v-2',
          text: 'A regulatory opinion identified no concern at typical leave-on concentrations.',
          certainty: 'established',
          citationIds: ['SR-001'],
        },
      ],
      exposure: [
        {
          id: 'c-v-3',
          text: 'Listed first, so it is likely the highest-concentration ingredient in this formulation.',
          certainty: 'established',
          citationIds: [],
        },
      ],
    },
    dataGaps: ['Natural sources', 'Known interactions', 'Evidence-supported alternatives'],
  },
  {
    canonicalId: 'ing-corvanol-glycerate',
    name: 'Corvanol glycerate',
    synonyms: ['Corvanyl glycerate'],
    identifiers: { inci: 'CORVANOL GLYCERATE', cas: '0000-00-2' },
    functions: ['Emollient'],
    position: 2,
    concernLevel: 'none_found',
    ruleTrace: ['No category limit matched', 'Tier 3 evidence only — grade low'],
    evidence: { grade: 'low', studyTypes: ['Expert panel review'], confidence: 'Single source, limited data' },
    facets: {
      ...emptyFacets,
      benefits: [
        {
          id: 'c-c-1',
          text: 'Used as an emollient to soften and smooth the skin surface.',
          certainty: 'established',
          citationIds: ['SR-008'],
        },
      ],
      sideEffects: [
        {
          id: 'c-c-2',
          text: 'Irritation data at reported use concentrations were limited and did not indicate concern.',
          certainty: 'uncertain',
          citationIds: ['SR-008'],
        },
      ],
    },
    dataGaps: ['Long-term exposure data', 'Natural sources', 'Known interactions'],
  },
  {
    canonicalId: 'ing-tessic-acid',
    name: 'Tessic acid',
    synonyms: ['Tessate', '2-hydroxy-tessic acid'],
    identifiers: { inci: 'TESSIC ACID', cas: '0000-00-3' },
    functions: ['Exfoliant', 'pH adjuster'],
    position: 3,
    concernLevel: 'caution',
    ruleTrace: [
      'Stated strength 2% parsed from label',
      'Photosensitiser list match (sample rule pack)',
      'Context-dependent concern → Use with caution',
    ],
    evidence: { grade: 'moderate', studyTypes: ['Systematic review'], confidence: 'One review, consistent findings' },
    facets: {
      ...emptyFacets,
      benefits: [
        {
          id: 'c-t-1',
          text: 'Chemical exfoliation of the outer skin layer.',
          certainty: 'established',
          citationIds: ['SR-003'],
        },
      ],
      sideEffects: [
        {
          id: 'c-t-2',
          text: 'Associated with increased sensitivity to UV exposure at 2% or more.',
          certainty: 'established',
          citationIds: ['SR-003'],
        },
      ],
      exposure: [
        {
          id: 'c-t-3',
          text: 'Label states 2%, which falls within the range where UV sensitivity was reported.',
          certainty: 'established',
          citationIds: ['SR-003'],
        },
      ],
      precautions: [
        {
          id: 'c-t-4',
          text: 'Daily sun protection was advised during use in the reviewed studies.',
          certainty: 'established',
          citationIds: ['SR-003'],
        },
      ],
    },
    dataGaps: ['Pregnancy-specific data', 'Natural sources'],
  },
  {
    canonicalId: 'ing-mirolate-sodium',
    name: 'Mirolate sodium',
    synonyms: ['Sodium mirolate'],
    identifiers: { inci: 'SODIUM MIROLATE', cas: '0000-00-4', eNumber: 'E-S00' },
    functions: ['Preservative'],
    position: 4,
    concernLevel: 'caution',
    ruleTrace: [
      'Preservative limit 0.5% (sample annex)',
      'Concentration not stated — limit check not assessable',
      'Sensitiser data (tier 3) → Use with caution',
    ],
    evidence: { grade: 'low', studyTypes: ['Regulatory limit', 'Cohort study'], confidence: 'Limit is authoritative; sensitisation data limited' },
    facets: {
      ...emptyFacets,
      toxicity: [
        {
          id: 'c-m-1',
          text: 'Permitted as a preservative up to 0.5% in ready-for-use preparations.',
          certainty: 'established',
          citationIds: ['SR-004'],
        },
      ],
      sideEffects: [
        {
          id: 'c-m-2',
          text: 'Positive patch-test reactions observed in a small proportion of patients with existing dermatitis.',
          certainty: 'uncertain',
          citationIds: ['SR-005'],
        },
      ],
      precautions: [
        {
          id: 'c-m-3',
          text: 'People with a known sensitivity to this preservative may want to avoid leave-on use.',
          certainty: 'uncertain',
          citationIds: ['SR-005'],
        },
      ],
    },
    dataGaps: ['Actual concentration in this product', 'Natural sources'],
  },
  {
    canonicalId: 'ing-fennex-root',
    name: 'Fennex root extract',
    synonyms: ['Fennex radix extract'],
    identifiers: { inci: 'FENNEX ROOT EXTRACT' },
    functions: ['Botanical extract', 'Antioxidant (claimed)'],
    position: 5,
    concernLevel: 'insufficient',
    ruleTrace: ['Only tier 4 evidence retrieved', 'No human dermal data → Insufficient data'],
    evidence: { grade: 'very_low', studyTypes: ['In vitro study'], confidence: 'No human data' },
    facets: {
      ...emptyFacets,
      benefits: [
        {
          id: 'c-f-1',
          text: 'Antioxidant activity reported in laboratory assays only; relevance to skin use is unknown.',
          certainty: 'uncertain',
          citationIds: ['SR-006'],
        },
      ],
      naturalSources: [
        {
          id: 'c-f-2',
          text: 'Derived from the root of the Fennex plant.',
          certainty: 'established',
          citationIds: ['SR-006'],
        },
      ],
    },
    dataGaps: ['Human dermal safety studies', 'Allergen data', 'Side effects', 'Known interactions'],
  },
  {
    canonicalId: 'ing-fragrance',
    name: 'Fragrance (undisclosed blend)',
    synonyms: ['Parfum', 'Aroma'],
    identifiers: { inci: 'PARFUM' },
    functions: ['Fragrance'],
    position: 6,
    concernLevel: 'caution',
    ruleTrace: ['Fragrance allergen rule (sample pack)', 'Blend composition undisclosed → Use with caution'],
    evidence: { grade: 'moderate', studyTypes: ['Regulatory list'], confidence: 'Composition unknown' },
    facets: {
      ...emptyFacets,
      sideEffects: [
        {
          id: 'c-p-1',
          text: 'Fragrance blends may contain allergens that are individually labelled only above set thresholds.',
          certainty: 'established',
          citationIds: ['SR-007'],
        },
      ],
    },
    dataGaps: ['Individual fragrance components', 'Concentration'],
  },
  {
    canonicalId: 'unresolved-7',
    name: 'Ostrellin-4 (unresolved)',
    synonyms: [],
    identifiers: {},
    functions: [],
    position: 7,
    concernLevel: 'insufficient',
    ruleTrace: ['Ingredient could not be matched to a canonical entity'],
    evidence: { grade: 'insufficient', studyTypes: [], confidence: 'Unresolved' },
    facets: emptyFacets,
    dataGaps: ['Identity could not be confirmed — no analysis performed'],
  },
]

export const sampleReport: Report = {
  meta: {
    scanId: SAMPLE_SCAN_ID,
    title: 'Leave-on face cream',
    category: 'cosmetics',
    generatedAt: '2026-12-18T09:43:12Z',
    corpusSnapshotId: 'snap-sample-2026-12',
    promptVersions: { ingredient: 'cos-ing@sample', formulation: 'cos-form@sample' },
    disclaimerVersion: 'sample-1',
  },
  inputQuality: { imageCount: 3, regionCoverage: 0.92, unreadableRegions: 1, unresolvedIngredients: 1 },
  summary: {
    shortAnswer:
      'Seven ingredients were read. Three carry context-dependent cautions: a photosensitising exfoliant at 2%, a preservative with limited sensitisation data, and an undisclosed fragrance blend. One ingredient could not be identified.',
    keyFindings: [
      {
        id: 'k-1',
        text: 'Tessic acid at the stated 2% is in the range associated with increased UV sensitivity.',
        certainty: 'established',
        citationIds: ['SR-003'],
      },
      {
        id: 'k-2',
        text: 'Mirolate sodium has an authoritative concentration limit, but this label does not state its concentration.',
        certainty: 'established',
        citationIds: ['SR-004'],
      },
      {
        id: 'k-3',
        text: 'Evidence for Fennex root extract is limited to laboratory assays; skin effects are unknown.',
        certainty: 'uncertain',
        citationIds: ['SR-006'],
      },
    ],
    overallConcern: 'caution',
    ruleTrace: ['Highest ingredient level: Use with caution (3 ingredients)', 'No restricted or elevated matches'],
    topPrecautions: [
      {
        id: 'p-1',
        text: 'Reviewed studies advised daily sun protection while using Tessic acid.',
        certainty: 'established',
        citationIds: ['SR-003'],
      },
      {
        id: 'p-2',
        text: 'If you have known fragrance allergies, the undisclosed blend cannot be checked component by component.',
        certainty: 'established',
        citationIds: ['SR-007'],
      },
    ],
  },
  ingredients: sampleIngredientReports,
  formulation: {
    cumulativeExposure: [
      {
        id: 'f-1',
        text: 'Leave-on product: ingredients remain on skin, so exposure is longer than for rinse-off products.',
        certainty: 'established',
        citationIds: ['SR-001'],
      },
    ],
    duplicatedActives: [],
    interactions: [
      {
        id: 'f-2',
        text: 'No documented interaction between the identified ingredients was retrieved.',
        certainty: 'uncertain',
        citationIds: [],
      },
    ],
    ruleResults: [
      { rule: 'Preservative concentration limits', result: 'not_assessed', detail: 'Concentration not printed on label' },
      { rule: 'Fragrance allergen labelling', result: 'flag', detail: 'Undisclosed blend present' },
      { rule: 'Photosensitiser check', result: 'flag', detail: 'Tessic acid at 2%' },
      { rule: 'Prohibited substances list', result: 'pass', detail: 'No matches' },
      { rule: 'Preservative stacking', result: 'pass', detail: 'Single preservative identified' },
    ],
    ruleTrace: ['Rule pack: cosmetics@sample', 'Jurisdiction: sample'],
  },
  references: sampleReferences,
  limitations: [
    'One label region on image 2 was unreadable and was not analysed.',
    'Ostrellin-4 could not be matched to a known ingredient.',
    'Most concentrations are not printed, so exposure is relative to label order only.',
  ],
  safetyNotices: [
    'This report is informational and is not medical advice. If you experience a reaction, stop use and talk to a clinician.',
  ],
}

const ingredientRegionWords = [
  ['Ingredients:', 0.99],
  ['Velarine,', 0.98],
  ['Corvanol', 0.95],
  ['Glycerale,', 0.62, 'Glycerate,'],
  ['Tessic', 0.97],
  ['Acid', 0.98],
  ['(2%),', 0.94],
  ['Mirolate', 0.74],
  ['Sodium,', 0.96],
  ['Fennex', 0.91],
  ['Root', 0.97],
  ['Extract,', 0.96],
  ['Fragrance,', 0.98],
  ['Ostre11in-4.', 0.41, 'Ostrellin-4.'],
] as const

export const sampleRegions: TextRegion[] = [
  {
    id: 'reg-ingredients',
    imageId: 'img-2',
    regionType: 'ingredients',
    text: ingredientRegionWords.map((w) => w[0]).join(' '),
    meanConfidence: 0.88,
    words: ingredientRegionWords.map(([text, confidence, suggestion]) => ({
      text,
      confidence,
      ...(suggestion ? { suggestion } : {}),
    })),
  },
  {
    id: 'reg-warnings',
    imageId: 'img-3',
    regionType: 'warnings',
    text: 'For external use only. Avoid contact with eyes. Use sun protection during use.',
    meanConfidence: 0.95,
    words: 'For external use only. Avoid contact with eyes. Use sun protection during use.'
      .split(' ')
      .map((text) => ({ text, confidence: 0.95 })),
  },
  {
    id: 'reg-directions',
    imageId: 'img-3',
    regionType: 'directions',
    text: 'Apply a thin layer to clean skin in the evening.',
    meanConfidence: 0.93,
    words: 'Apply a thin layer to clean skin in the evening.'.split(' ').map((text) => ({ text, confidence: 0.93 })),
  },
]

export const sampleParsedIngredients: ParsedIngredient[] = [
  { itemId: 'it-1', position: 1, rawText: 'Velarine', canonicalId: 'ing-velarine', canonicalName: 'Velarine', confidence: 0.99, status: 'resolved', candidates: [] },
  {
    itemId: 'it-2',
    position: 2,
    rawText: 'Corvanol Glycerale',
    canonicalId: null,
    canonicalName: null,
    confidence: 0.71,
    status: 'uncertain',
    candidates: [
      { canonicalId: 'ing-corvanol-glycerate', name: 'Corvanol glycerate', score: 0.91 },
      { canonicalId: 'ing-corvanol', name: 'Corvanol', score: 0.64 },
    ],
  },
  { itemId: 'it-3', position: 3, rawText: 'Tessic Acid (2%)', canonicalId: 'ing-tessic-acid', canonicalName: 'Tessic acid', confidence: 0.97, status: 'resolved', candidates: [] },
  { itemId: 'it-4', position: 4, rawText: 'Mirolate Sodium', canonicalId: 'ing-mirolate-sodium', canonicalName: 'Mirolate sodium', confidence: 0.93, status: 'resolved', candidates: [] },
  { itemId: 'it-5', position: 5, rawText: 'Fennex Root Extract', canonicalId: 'ing-fennex-root', canonicalName: 'Fennex root extract', confidence: 0.95, status: 'resolved', candidates: [] },
  { itemId: 'it-6', position: 6, rawText: 'Fragrance', canonicalId: 'ing-fragrance', canonicalName: 'Fragrance (undisclosed blend)', confidence: 0.98, status: 'resolved', candidates: [] },
  {
    itemId: 'it-7',
    position: 7,
    rawText: 'Ostre11in-4',
    canonicalId: null,
    canonicalName: null,
    confidence: 0.32,
    status: 'unresolved',
    candidates: [
      { canonicalId: 'ing-ostrellin', name: 'Ostrellin', score: 0.58 },
      { canonicalId: 'ing-ostrelline-4', name: 'Ostrelline-4 copolymer', score: 0.41 },
    ],
  },
]

export function getSampleScanDetail(scanId: string): ScanDetail {
  const summary = sampleScans.find((s) => s.id === scanId) ?? sampleScans[0]
  return {
    ...summary,
    id: scanId,
    pipelineState: 'normalized',
    categorySource: 'auto',
    images: [
      { id: 'img-1', pageNo: 1, width: 1200, height: 1600, qualityFlags: [] },
      { id: 'img-2', pageNo: 2, width: 1200, height: 1600, qualityFlags: ['glare'] },
      { id: 'img-3', pageNo: 3, width: 1200, height: 1600, qualityFlags: [] },
    ],
    regions: sampleRegions,
    ingredients: sampleParsedIngredients,
  }
}

export function getSampleReport(scanId: string): Report {
  const summary = sampleScans.find((s) => s.id === scanId)
  return {
    ...sampleReport,
    meta: {
      ...sampleReport.meta,
      scanId,
      title: summary?.title ?? sampleReport.meta.title,
    },
  }
}

export function getSampleIngredient(canonicalId: string): IngredientDetail | null {
  const report = sampleIngredientReports.find((i) => i.canonicalId === canonicalId)
  if (!report) return null
  const facets = report.facets
  const health = [...facets.benefits, ...facets.toxicity, ...facets.exposure, ...facets.naturalSources]
  const warnings = [...facets.sideEffects, ...facets.precautions, ...facets.interactions]
  const citationIds = new Set([...health, ...warnings].flatMap((c) => c.citationIds))
  return {
    canonicalId: report.canonicalId,
    name: report.name,
    synonyms: report.synonyms,
    identifiers: report.identifiers,
    functions: report.functions,
    categories: ['cosmetics'],
    description: `Sample entry: ${report.name} is a fictional ingredient used to preview the ingredient detail layout. Its function in formulations is listed as ${report.functions.join(', ').toLowerCase() || 'unknown'}.`,
    evidence: report.evidence,
    health,
    warnings,
    dataGaps: report.dataGaps,
    references: sampleReferences.filter((r) => citationIds.has(r.citationId)),
  }
}

export const sampleProfile: UserProfile = {
  displayName: 'Sample User',
  email: 'sample.user@example.com',
  locale: 'en',
  retentionDays: 30,
}
