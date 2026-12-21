"use client";

import Link from "next/link";
import { ArrowUpRight, CircleDashed, TriangleAlert } from "lucide-react";
import type { IngredientReport, ParsedIngredient } from "@/lib/api/types";
import { FACET_LABELS } from "@/lib/constants";
import { cn } from "@/lib/utils";
import { ConcernBadge, EvidenceBadge } from "@/components/shared/badges";
import { ClaimText } from "@/components/shared/citations";
import { MethodNote, SubHeading } from "@/components/report/report-section";
import {
  FACET_KEYS,
  FACET_SHORT,
  type FacetKey,
  isUnidentified,
  matchParsed,
  sortIngredients,
  statedAmount,
} from "@/components/report/report-utils";
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

const IDENTIFIER_LABEL = {
  inci: "INCI",
  cas: "CAS",
  eNumber: "E number",
  unii: "UNII",
} as const;

const TAB_GROUPS: { value: string; label: string; facets: FacetKey[] }[] = [
  {
    value: "effects",
    label: "Benefits & concerns",
    facets: ["benefits", "sideEffects", "toxicity", "precautions"],
  },
  {
    value: "use",
    label: "Exposure & interactions",
    facets: ["exposure", "interactions"],
  },
  {
    value: "sources",
    label: "Sources & alternatives",
    facets: ["naturalSources", "alternatives"],
  },
];

export function IngredientList({
  ingredients,
  parsed,
}: {
  ingredients: IngredientReport[];
  parsed?: ParsedIngredient[];
}) {
  const sorted = sortIngredients(ingredients);
  return (
    <>
      <MethodNote>
        Ingredients appear in label order. Each row shows which of the eight
        evidence topics returned at least one cited claim. A filled marker means
        evidence was retrieved for that topic, not that the finding is
        favourable.
      </MethodNote>
      <IngredientSummaryTable ingredients={sorted} parsed={parsed} />
      <div className="flex flex-col gap-3">
        <SubHeading aside="Expand an ingredient for every cited claim">
          Detailed ingredient profiles
        </SubHeading>
        <Accordion
          multiple
          className="rounded-lg border border-border bg-background"
        >
          {sorted.map((ing) => (
            <IngredientProfile
              key={`${ing.canonicalId}-${ing.position}`}
              ing={ing}
              raw={matchParsed(ing, parsed)}
            />
          ))}
        </Accordion>
      </div>
    </>
  );
}

function IngredientSummaryTable({
  ingredients,
  parsed,
}: {
  ingredients: IngredientReport[];
  parsed?: ParsedIngredient[];
}) {
  return (
    <div className="overflow-x-auto rounded-lg border border-border">
      <Table className="min-w-[48rem]">
        <caption className="sr-only">
          Summary of every ingredient, its identification and evidence coverage
        </caption>
        <TableHeader>
          <TableRow className="bg-muted/50">
            <TableHead className="w-10">#</TableHead>
            <TableHead>Ingredient</TableHead>
            <TableHead>Identification</TableHead>
            <TableHead>Evidence</TableHead>
            <TableHead>
              <span className="sr-only">Evidence </span>Topic coverage
            </TableHead>
            <TableHead className="text-right">Finding level</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {ingredients.map((ing) => {
            const raw = matchParsed(ing, parsed);
            const amount = statedAmount(raw?.rawText);
            const unidentified = isUnidentified(ing);
            return (
              <TableRow key={`${ing.canonicalId}-${ing.position}`}>
                <TableCell className="align-top font-mono text-xs text-muted-foreground tabular-nums">
                  {ing.position}
                </TableCell>
                <TableCell className="max-w-56 align-top whitespace-normal">
                  <span className="font-medium">{ing.name}</span>
                  {amount ? (
                    <span className="ml-1.5 font-mono text-xs text-primary">
                      {amount}
                    </span>
                  ) : null}
                  <span className="block text-xs text-muted-foreground">
                    {ing.functions.length
                      ? ing.functions.join(" · ")
                      : "Function unknown"}
                  </span>
                </TableCell>
                <TableCell className="align-top whitespace-normal">
                  {unidentified ? (
                    <span className="inline-flex items-center gap-1 text-xs font-medium text-warning-foreground">
                      <TriangleAlert className="size-3.5" aria-hidden="true" />
                      Not identified
                    </span>
                  ) : (
                    <span className="text-xs">{ing.evidence.confidence}</span>
                  )}
                  {raw?.confidence !== undefined ? (
                    <span className="block font-mono text-[11px] text-muted-foreground tabular-nums">
                      match {Math.round(raw.confidence * 100)}%
                    </span>
                  ) : null}
                </TableCell>
                <TableCell className="align-top">
                  <EvidenceBadge grade={ing.evidence.grade} />
                </TableCell>
                <TableCell className="align-top">
                  <CoverageMarkers ing={ing} />
                </TableCell>
                <TableCell className="text-right align-top">
                  <ConcernBadge
                    level={ing.concernLevel}
                    size="sm"
                    interactive={false}
                  />
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </div>
  );
}

function CoverageMarkers({ ing }: { ing: IngredientReport }) {
  const covered = FACET_KEYS.filter((f) => ing.facets[f].length > 0);
  return (
    <span className="flex items-center gap-2">
      <span
        className="flex gap-0.5"
        role="img"
        aria-label={`Evidence retrieved for ${covered.length} of ${FACET_KEYS.length} topics${
          covered.length
            ? `: ${covered.map((f) => FACET_SHORT[f]).join(", ")}`
            : ""
        }`}
      >
        {FACET_KEYS.map((f) => (
          <span
            key={f}
            title={`${FACET_SHORT[f]}: ${ing.facets[f].length ? `${ing.facets[f].length} cited` : "no data"}`}
            className={cn(
              "h-4 w-2 rounded-sm",
              ing.facets[f].length
                ? "bg-primary"
                : "border border-dashed border-muted-foreground/40",
            )}
          />
        ))}
      </span>
      <span className="font-mono text-xs text-muted-foreground tabular-nums">
        {covered.length}/{FACET_KEYS.length}
      </span>
    </span>
  );
}

function IngredientProfile({
  ing,
  raw,
}: {
  ing: IngredientReport;
  raw?: ParsedIngredient;
}) {
  const amount = statedAmount(raw?.rawText);
  const unidentified = isUnidentified(ing);
  const identifiers = (
    Object.keys(IDENTIFIER_LABEL) as (keyof typeof IDENTIFIER_LABEL)[]
  ).filter((k) => ing.identifiers[k]);

  return (
    <AccordionItem value={`${ing.canonicalId}-${ing.position}`} className="px-3 md:px-4">
      <AccordionTrigger className="py-4 hover:no-underline">
        <span className="flex min-w-0 flex-1 flex-col gap-2 text-left sm:flex-row sm:items-center sm:gap-4">
          <span className="flex min-w-0 items-baseline gap-3">
            <span className="w-5 shrink-0 font-mono text-xs text-muted-foreground tabular-nums">
              {ing.position}
            </span>
            <span className="flex min-w-0 flex-col">
              <span className="truncate font-medium text-foreground">
                {ing.name}
                {amount ? (
                  <span className="ml-2 font-mono text-xs text-primary">
                    {amount}
                  </span>
                ) : null}
              </span>
              <span className="truncate text-xs font-normal text-muted-foreground">
                {ing.functions.length
                  ? ing.functions.join(" · ")
                  : "Function unknown"}
              </span>
            </span>
          </span>
          <span className="flex flex-wrap items-center gap-3 pl-8 sm:ml-auto sm:pl-0">
            <CoverageMarkers ing={ing} />
            <ConcernBadge
              level={ing.concernLevel}
              size="sm"
              interactive={false}
            />
          </span>
        </span>
      </AccordionTrigger>
      <AccordionContent className="flex flex-col gap-5 pb-6 sm:pl-8">
        {unidentified ? (
          <p className="flex items-start gap-2 rounded-lg border border-warning/50 bg-warning/10 px-3 py-2.5 text-sm leading-relaxed">
            <TriangleAlert
              className="mt-0.5 size-4 shrink-0 text-warning-foreground"
              aria-hidden="true"
            />
            This text could not be matched to a known ingredient, so no evidence
            was retrieved. Check the label or ask the manufacturer what it
            refers to.
          </p>
        ) : null}

        <dl className="grid grid-cols-2 gap-3 rounded-lg bg-muted/60 p-3 text-sm md:grid-cols-4">
          <Meta label="As printed" value={raw?.rawText} mono />
          <Meta label="Stated amount" value={amount ?? "Not printed"} mono />
          <Meta
            label="Match confidence"
            value={
              raw?.confidence !== undefined
                ? `${Math.round(raw.confidence * 100)}%`
                : undefined
            }
            mono
          />
          <Meta label="Identification" value={ing.evidence.confidence} />
          {identifiers.map((k) => (
            <Meta
              key={k}
              label={IDENTIFIER_LABEL[k]}
              value={ing.identifiers[k]}
              mono
            />
          ))}
          {ing.synonyms.length ? (
            <Meta label="Also called" value={ing.synonyms.join(", ")} />
          ) : null}
        </dl>

        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs text-muted-foreground">
            Strongest evidence:
          </span>
          <EvidenceBadge grade={ing.evidence.grade} />
          {ing.evidence.studyTypes.map((t) => (
            <span
              key={t}
              className="rounded-full border border-border px-2 py-0.5 text-xs text-muted-foreground"
            >
              {t}
            </span>
          ))}
          {!ing.canonicalId.startsWith("unresolved") ? (
            <Link
              href={`/ingredients/${ing.canonicalId}`}
              className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline sm:ml-auto"
            >
              Ingredient page{" "}
              <ArrowUpRight className="size-3.5" aria-hidden="true" />
            </Link>
          ) : null}
        </div>

        <Tabs defaultValue="effects">
          <TabsList className="h-auto w-full flex-wrap justify-start sm:w-fit">
            {TAB_GROUPS.map((g) => {
              const n = g.facets.reduce(
                (sum, f) => sum + ing.facets[f].length,
                0,
              );
              return (
                <TabsTrigger
                  key={g.value}
                  value={g.value}
                  className="flex-none px-2.5"
                >
                  {g.label}
                  <span className="font-mono text-xs text-muted-foreground tabular-nums">
                    {n}
                  </span>
                </TabsTrigger>
              );
            })}
            <TabsTrigger value="trace" className="flex-none px-2.5">
              Gaps & reasoning
            </TabsTrigger>
          </TabsList>
          {TAB_GROUPS.map((g) => (
            <TabsContent key={g.value} value={g.value} className="pt-3">
              <div className="grid gap-x-8 gap-y-5 md:grid-cols-2">
                {g.facets.map((facet) => (
                  <FacetBlock
                    key={facet}
                    label={FACET_LABELS[facet]}
                    claims={ing.facets[facet]}
                  />
                ))}
              </div>
            </TabsContent>
          ))}
          <TabsContent value="trace" className="flex flex-col gap-5 pt-3">
            <div className="flex flex-col gap-2">
              <SubHeading>Stated data gaps</SubHeading>
              {ing.dataGaps.length ? (
                <ul className="flex flex-wrap gap-1.5">
                  {ing.dataGaps.map((g) => (
                    <li
                      key={g}
                      className="rounded-full border border-dashed border-border px-2 py-0.5 text-xs text-muted-foreground"
                    >
                      {g}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted-foreground">
                  No data gaps were reported.
                </p>
              )}
            </div>
            <div className="flex flex-col gap-2">
              <SubHeading>Why this finding level (rule trace)</SubHeading>
              <ol className="flex flex-col gap-1 border-l border-border pl-3 font-mono text-xs leading-relaxed text-muted-foreground">
                {ing.ruleTrace.map((r) => (
                  <li key={r}>{r}</li>
                ))}
              </ol>
            </div>
          </TabsContent>
        </Tabs>
      </AccordionContent>
    </AccordionItem>
  );
}

function FacetBlock({
  label,
  claims,
}: {
  label: string;
  claims: IngredientReport["facets"][FacetKey];
}) {
  return (
    <div className="flex flex-col gap-2">
      <SubHeading aside={claims.length ? `${claims.length} cited` : undefined}>
        {label}
      </SubHeading>
      {claims.length ? (
        claims.map((c) => <ClaimText key={c.id} claim={c} />)
      ) : (
        <p className="inline-flex items-center gap-1.5 text-sm text-muted-foreground">
          <CircleDashed className="size-3.5" aria-hidden="true" />
          No evidence retrieved
        </p>
      )}
    </div>
  );
}

function Meta({
  label,
  value,
  mono,
}: {
  label: string;
  value?: string;
  mono?: boolean;
}) {
  return (
    <div className="flex min-w-0 flex-col gap-0.5">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd
        className={
          mono ? "font-mono text-xs break-words" : "text-sm break-words"
        }
      >
        {value ?? "—"}
      </dd>
    </div>
  );
}
