import type {
  Claim,
  ConcernLevel,
  EvidenceGrade,
  IngredientFacets,
  IngredientReport,
  ParsedIngredient,
  Reference,
  Report,
} from "@/lib/api/types";

export const CONCERN_ORDER: ConcernLevel[] = [
  "restricted",
  "elevated",
  "caution",
  "none_found",
  "insufficient",
];
export const GRADE_ORDER: EvidenceGrade[] = [
  "high",
  "moderate",
  "low",
  "very_low",
  "insufficient",
];

export const CONCERN_BAR: Record<ConcernLevel, string> = {
  restricted: "bg-destructive",
  elevated: "bg-destructive/60",
  caution: "bg-warning",
  none_found: "bg-primary",
  insufficient: "bg-muted-foreground/30",
};

export const GRADE_BAR: Record<EvidenceGrade, string> = {
  high: "bg-primary",
  moderate: "bg-primary/70",
  low: "bg-primary/45",
  very_low: "bg-primary/25",
  insufficient: "bg-muted-foreground/30",
};

export type FacetKey = keyof IngredientFacets;

export function sortIngredients(ingredients: IngredientReport[]) {
  return [...ingredients].sort((a, b) => a.position - b.position);
}

export function isUnresolved(ing: IngredientReport) {
  return (
    ing.evidence.grade === "insufficient" &&
    ing.functions.length === 0 &&
    ing.synonyms.length === 0
  );
}

export function countBy<T extends string>(keys: T[], values: T[]) {
  const counts = Object.fromEntries(keys.map((k) => [k, 0])) as Record<
    T,
    number
  >;
  for (const v of values) counts[v] = (counts[v] ?? 0) + 1;
  return counts;
}

export function claimsFor(ing: IngredientReport, facets: FacetKey[]): Claim[] {
  return facets.flatMap((f) => ing.facets[f]);
}

const AMOUNT_PATTERN =
  /(\d+(?:[.,]\d+)?)\s*(%|mg|mcg|µg|g|iu|ml|kcal)(?![a-z])/i;

/** Reads an amount that is printed on the label next to the ingredient, e.g. "Tessic Acid (2%)". */
export function statedAmount(rawText: string | undefined) {
  if (!rawText) return null;
  const match = rawText.match(AMOUNT_PATTERN);
  if (!match) return null;
  const unit = match[2].toLowerCase() === "iu" ? "IU" : match[2];
  return `${match[1]}${unit === "%" ? "" : " "}${unit}`;
}

export function matchParsed(
  ing: IngredientReport,
  parsed: ParsedIngredient[] | undefined,
) {
  if (!parsed) return undefined;
  return (
    parsed.find((p) => p.canonicalId === ing.canonicalId) ??
    parsed.find((p) => p.position === ing.position)
  );
}

/** Maps each citation id to the ingredients (and report sections) that cite it. */
export function citationUsage(report: Report) {
  const usage = new Map<string, Set<string>>();
  const add = (claims: Claim[], label: string) => {
    for (const c of claims) {
      for (const id of c.citationIds) {
        if (!usage.has(id)) usage.set(id, new Set());
        usage.get(id)!.add(label);
      }
    }
  };
  for (const ing of report.ingredients)
    add(Object.values(ing.facets).flat(), ing.name);
  add(
    [...report.summary.keyFindings, ...report.summary.topPrecautions],
    "Summary",
  );
  add(
    [
      ...report.formulation.cumulativeExposure,
      ...report.formulation.interactions,
    ],
    "Formulation",
  );
  return usage;
}

export const FACET_KEYS: FacetKey[] = [
  "benefits",
  "sideEffects",
  "toxicity",
  "exposure",
  "interactions",
  "naturalSources",
  "alternatives",
  "precautions",
];

export const FACET_SHORT: Record<FacetKey, string> = {
  benefits: "Benefits",
  sideEffects: "Side effects",
  toxicity: "Toxicity",
  exposure: "Exposure",
  interactions: "Interactions",
  naturalSources: "Sources",
  alternatives: "Alternatives",
  precautions: "Precautions",
};

export function isUnidentified(ing: IngredientReport) {
  return (
    ing.canonicalId.startsWith("unresolved") ||
    ing.evidence.confidence === "Unresolved"
  );
}

/** Counts of what the report could not establish. */
export function gapSummary(report: Report) {
  const unresolved = report.ingredients.filter(isUnidentified);
  const insufficient = report.ingredients.filter(
    (i) => i.concernLevel === "insufficient" && !isUnidentified(i),
  );
  const uncertainClaims = report.ingredients.reduce(
    (n, i) =>
      n +
      Object.values(i.facets)
        .flat()
        .filter((c) => c.certainty === "uncertain").length,
    0,
  );
  const emptyTopics = report.ingredients.reduce(
    (n, i) => n + FACET_KEYS.filter((f) => i.facets[f].length === 0).length,
    0,
  );
  return {
    unresolved: unresolved.length,
    insufficient: insufficient.length,
    uncertainClaims,
    emptyTopics,
    totalTopics: report.ingredients.length * FACET_KEYS.length,
    total: unresolved.length + insufficient.length + uncertainClaims,
  };
}

export function referencesByGrade(references: Reference[]) {
  return countBy(
    GRADE_ORDER,
    references.map((r) => r.evidenceGrade),
  );
}
