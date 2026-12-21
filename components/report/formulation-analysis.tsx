import type { Report, RuleResult } from "@/lib/api/types";
import { CATEGORY_META } from "@/lib/constants";
import { cn } from "@/lib/utils";
import { ClaimText } from "@/components/shared/citations";
import {
  EmptyNote,
  StackedBar,
  SubHeading,
} from "@/components/report/report-section";
import { sortIngredients } from "@/components/report/report-utils";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

const RULE_STYLE: Record<RuleResult["result"], string> = {
  flag: "bg-warning/20 text-warning-foreground",
  pass: "bg-accent text-accent-foreground",
  not_assessed: "bg-muted text-muted-foreground",
};
const RULE_LABEL: Record<RuleResult["result"], string> = {
  flag: "Flag",
  pass: "Pass",
  not_assessed: "Not assessed",
};
const RULE_RANK: Record<RuleResult["result"], number> = {
  flag: 0,
  not_assessed: 1,
  pass: 2,
};

export function FormulationAnalysis({ report }: { report: Report }) {
  const { formulation, meta } = report;
  const category = CATEGORY_META[meta.category];
  const rules = [...formulation.ruleResults].sort(
    (a, b) => RULE_RANK[a.result] - RULE_RANK[b.result],
  );
  const counts = { flag: 0, pass: 0, not_assessed: 0 };
  for (const r of rules) counts[r.result]++;
  const functions = new Map<string, string[]>();
  for (const ing of sortIngredients(report.ingredients)) {
    for (const fn of ing.functions)
      functions.set(fn, [...(functions.get(fn) ?? []), ing.name]);
  }

  return (
    <>
      <dl className="grid gap-3 rounded-lg bg-muted/60 p-3 text-sm sm:grid-cols-3">
        <div className="flex flex-col gap-0.5">
          <dt className="text-xs text-muted-foreground">Category</dt>
          <dd>{category.label}</dd>
        </div>
        <div className="flex flex-col gap-0.5">
          <dt className="text-xs text-muted-foreground">Exposure model</dt>
          <dd>{category.exposure}</dd>
        </div>
        <div className="flex flex-col gap-0.5">
          <dt className="text-xs text-muted-foreground">Assessed against</dt>
          <dd>{category.lens}</dd>
        </div>
      </dl>

      <div className="flex flex-col gap-3">
        <SubHeading>Category rule checks</SubHeading>
        <StackedBar
          label="Rule check outcomes"
          segments={[
            {
              key: "flag",
              label: "Flagged",
              value: counts.flag,
              className: "bg-warning",
            },
            {
              key: "na",
              label: "Not assessed",
              value: counts.not_assessed,
              className: "bg-muted-foreground/30",
            },
            {
              key: "pass",
              label: "Passed",
              value: counts.pass,
              className: "bg-primary",
            },
          ]}
        />
        <div className="overflow-x-auto rounded-lg border border-border">
          <Table>
            <TableHeader>
              <TableRow className="bg-muted/50">
                <TableHead className="w-32">Result</TableHead>
                <TableHead>Rule</TableHead>
                <TableHead className="hidden md:table-cell">Detail</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rules.map((r) => (
                <TableRow key={r.rule}>
                  <TableCell className="align-top">
                    <span
                      className={cn(
                        "inline-flex h-6 items-center rounded-full px-2 text-xs font-medium",
                        RULE_STYLE[r.result],
                      )}
                    >
                      {RULE_LABEL[r.result]}
                    </span>
                  </TableCell>
                  <TableCell className="align-top whitespace-normal">
                    <span className="font-medium">{r.rule}</span>
                    <span className="mt-0.5 block text-muted-foreground md:hidden">
                      {r.detail}
                    </span>
                  </TableCell>
                  <TableCell className="hidden align-top whitespace-normal text-muted-foreground md:table-cell">
                    {r.detail}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </div>

      <div className="grid gap-5 md:grid-cols-2">
        <div className="flex flex-col gap-3">
          <SubHeading>Ingredient roles in this formula</SubHeading>
          {functions.size ? (
            <ul className="flex flex-col divide-y divide-border rounded-lg border border-border">
              {[...functions.entries()].map(([fn, names]) => (
                <li
                  key={fn}
                  className="flex flex-col gap-0.5 px-3 py-2 sm:flex-row sm:items-baseline sm:gap-3"
                >
                  <span className="text-sm font-medium sm:w-40 sm:shrink-0">
                    {fn}
                  </span>
                  <span className="text-sm text-muted-foreground">
                    {names.join(", ")}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyNote>No ingredient functions were identified.</EmptyNote>
          )}
        </div>
        <div className="flex flex-col gap-3">
          <SubHeading>Duplicated actives</SubHeading>
          {formulation.duplicatedActives.length ? (
            <ul className="flex flex-wrap gap-1.5">
              {formulation.duplicatedActives.map((a) => (
                <li
                  key={a}
                  className="rounded-full bg-warning/15 px-2 py-0.5 text-xs text-warning-foreground"
                >
                  {a}
                </li>
              ))}
            </ul>
          ) : (
            <EmptyNote>No active ingredient appears more than once.</EmptyNote>
          )}
          <details className="text-sm">
            <summary className="cursor-pointer text-muted-foreground hover:text-foreground">
              Formulation rule trace
            </summary>
            <ol className="mt-2 flex flex-col gap-1 border-l border-border pl-3 font-mono text-xs text-muted-foreground">
              {[...report.summary.ruleTrace, ...formulation.ruleTrace].map(
                (r) => (
                  <li key={r}>{r}</li>
                ),
              )}
            </ol>
          </details>
        </div>
      </div>

      {formulation.cumulativeExposure.length ? (
        <div className="flex flex-col gap-2">
          <SubHeading>Whole-product exposure</SubHeading>
          {formulation.cumulativeExposure.map((c) => (
            <ClaimText key={c.id} claim={c} />
          ))}
        </div>
      ) : null}
    </>
  );
}
