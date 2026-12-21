export type Category = 'cosmetics' | 'food' | 'medicines' | 'supplements' | 'other'

export type EvidenceGrade = 'high' | 'moderate' | 'low' | 'very_low' | 'insufficient'

export type ConcernLevel = 'restricted' | 'elevated' | 'caution' | 'none_found' | 'insufficient'

export type ClaimCertainty = 'established' | 'uncertain'

export type PipelineState =
  | 'created'
  | 'uploaded'
  | 'ocr_done'
  | 'segmented'
  | 'normalized'
  | 'confirmed'
  | 'retrieved'
  | 'analysed'
  | 'validated'
  | 'reported'

export type ScanStatus = 'created' | 'processing' | 'needs_input' | 'complete' | 'failed'

export type RegionType =
  | 'ingredients'
  | 'actives'
  | 'supplement_facts'
  | 'nutrition_facts'
  | 'warnings'
  | 'directions'
  | 'claims'
  | 'noise'

export type StreamStage = 'uploading' | 'reading' | 'identifying' | 'retrieving' | 'analysing' | 'writing'

export interface ScanSummary {
  id: string
  title: string
  category: Category
  createdAt: string
  status: ScanStatus
  imageCount: number
  ingredientCount: number
  unresolvedCount: number
  overallConcern: ConcernLevel | null
}

export interface OcrWord {
  text: string
  confidence: number
  suggestion?: string
}

export interface TextRegion {
  id: string
  imageId: string
  regionType: RegionType
  text: string
  meanConfidence: number
  words: OcrWord[]
}

export interface IngredientCandidate {
  canonicalId: string
  name: string
  score: number
}

export type ResolutionStatus = 'resolved' | 'uncertain' | 'unresolved' | 'unknown'

export type IngredientRole = 'active' | 'inactive' | 'nutrient' | 'food_additive' | 'warning' | 'other'

export type IngredientMatchType =
  | 'exact_common'
  | 'exact_scientific'
  | 'exact_chemical'
  | 'exact_synonym'
  | 'exact_abbreviation'
  | 'exact_identifier'
  | 'fuzzy_candidate'
  | 'ambiguous_alias'
  | 'user_confirmed'
  | 'none'

export interface ParsedIngredient {
  itemId: string
  position: number
  rawText: string
  canonicalId: string | null
  canonicalName: string | null
  confidence: number
  status: ResolutionStatus
  role?: IngredientRole
  matchType?: IngredientMatchType
  matchedTerm?: string | null
  statedAmount?: string | null
  identifiers?: Record<string, string>
  ambiguityReason?: string | null
  sourceRegionId?: string | null
  candidates: IngredientCandidate[]
}

export interface IngredientGroups {
  active: ParsedIngredient[]
  inactive: ParsedIngredient[]
  nutrients: ParsedIngredient[]
  foodAdditives: ParsedIngredient[]
  warnings: ParsedIngredient[]
  other: ParsedIngredient[]
}

export interface ParsedIngredientsResult {
  items: ParsedIngredient[]
  groups?: IngredientGroups
  categoryRulesApplied?: Category | null
  ambiguousCount?: number
}

export interface ScanImage {
  id: string
  pageNo: number
  width: number
  height: number
  qualityFlags: string[]
}

export interface ScanDetail extends ScanSummary {
  pipelineState: PipelineState
  categorySource: 'auto' | 'user'
  images: ScanImage[]
  regions: TextRegion[]
  ingredients: ParsedIngredient[]
}

export interface Claim {
  id: string
  text: string
  certainty: ClaimCertainty
  citationIds: string[]
}

export interface IngredientIdentifiers {
  inci?: string
  cas?: string
  eNumber?: string
  unii?: string
}

export interface EvidenceSummary {
  grade: EvidenceGrade
  studyTypes: string[]
  confidence: string
}

export interface IngredientFacets {
  benefits: Claim[]
  sideEffects: Claim[]
  toxicity: Claim[]
  exposure: Claim[]
  interactions: Claim[]
  naturalSources: Claim[]
  alternatives: Claim[]
  precautions: Claim[]
}

export interface IngredientReport {
  canonicalId: string
  name: string
  synonyms: string[]
  identifiers: IngredientIdentifiers
  functions: string[]
  position: number
  concernLevel: ConcernLevel
  ruleTrace: string[]
  evidence: EvidenceSummary
  facets: IngredientFacets
  dataGaps: string[]
}

export type SourceKind =
  | 'regulatory'
  | 'scientific_research'
  | 'chemical_database'
  | 'authoritative_monograph'

export interface Reference {
  citationId: string
  source: string
  sourceKind?: SourceKind
  title: string
  identifier: string
  date: string
  excerpt: string
  studyType: string
  evidenceGrade: EvidenceGrade
  url?: string
  retrievedAt?: string
}

export interface RuleResult {
  rule: string
  result: 'pass' | 'flag' | 'not_assessed'
  detail: string
}

export interface Report {
  meta: {
    scanId: string
    title: string
    category: Category
    generatedAt: string
    corpusSnapshotId: string
    promptVersions: Record<string, string>
    disclaimerVersion: string
  }
  inputQuality: {
    imageCount: number
    regionCoverage: number
    unreadableRegions: number
    unresolvedIngredients: number
  }
  summary: {
    shortAnswer: string
    keyFindings: Claim[]
    overallConcern: ConcernLevel
    ruleTrace: string[]
    topPrecautions: Claim[]
  }
  ingredients: IngredientReport[]
  formulation: {
    cumulativeExposure: Claim[]
    duplicatedActives: string[]
    interactions: Claim[]
    ruleResults: RuleResult[]
    ruleTrace: string[]
  }
  references: Reference[]
  limitations: string[]
  safetyNotices: string[]
}

export interface IngredientDetail {
  canonicalId: string
  name: string
  synonyms: string[]
  identifiers: IngredientIdentifiers
  functions: string[]
  categories: Category[]
  description: string
  evidence: EvidenceSummary
  health: Claim[]
  warnings: Claim[]
  dataGaps: string[]
  references: Reference[]
}

export interface CategoryMeta {
  id: Category
  label: string
  description: string
  exposureModel: string
  disclaimer: string
}

export interface EvidenceGradeMeta {
  grade: EvidenceGrade
  label: string
  description: string
}

export interface UserProfile {
  displayName: string
  email: string | null
  locale: string
  retentionDays: number
}

export interface AuthSessionInfo {
  userId: string
  displayName: string
  email: string | null
  isAnonymous: boolean
  locale: string
  retentionDays: number
  scanCount: number
  freeScanLimit: number
}

export interface WeeklyActivityPoint {
  week: string
  scans: number
}

export interface UserStats {
  totalScans: number
  weeklyActivity: WeeklyActivityPoint[]
  concernCounts: Partial<Record<ConcernLevel, number>>
}

export interface FollowUpItem {
  id?: string
  question?: string
  answer: string
  citationIds: string[]
  refused: boolean
  reason?: string
  createdAt?: string
}

export interface ProblemDetail {
  type?: string
  title: string
  status: number
  detail?: string
  code?: string
}

export interface ScanEvent {
  type: 'stage' | 'partial' | 'needs_input' | 'done' | 'error'
  stage?: StreamStage
  data?: unknown
}

export interface OcrProcessResult {
  scanId: string
  engine: string
  status: ScanStatus
  imagesProcessed: number
  duplicateImagesSkipped: number
  deduplicatedLines: number
  regionsCreated: number
  ingredientsParsed: number
  unreadableImages: number
  warnings: string[]
}

export interface ChatMessage {
  id: string
  question: string
  answer: string
  provider?: string | null
  createdAt: string
}

export interface ScanChatResult {
  scanId: string
  title: string
  category: Category
  extractedText: string
  messages: ChatMessage[]
  latestAnswer?: string | null
}

export interface Paginated<T> {
  items: T[]
  nextCursor: string | null
}
