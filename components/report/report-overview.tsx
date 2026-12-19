import {
  CircleDashed,
  CircleHelp,
  FileWarning,
  TriangleAlert,
} from "lucide-react";
import type { Report } from "@/lib/api/types";
import { CONCERN_META, EVIDENCE_GRADE_META } from "@/lib/constants";
import { cn } from "@/lib/utils";
import { ConcernBadge } from "@/components/shared/badges";
import { CategoryIcon } from "@/components/shared/category-icon";
import { ClaimText } from "@/components/shared/citations";
import { StackedBar, SubHeading } from "@/components/report/report-section";
import {
  CONCERN_BAR,
  CONCERN_ORDER,
  GRADE_BAR,
  GRADE_ORDER,
  countBy,
  gapSummary,
} from "@/components/report/report-utils";

export function ReportOverview({ report }: { report: Report }) {
  const { meta, summary, inputQuality, ingredients, formulation } = report;
  const concernCounts = countBy(
    CONCERN_ORDER,
    ingredients.map((i) => i.concernLevel),
  );
  const gradeCounts = countBy(
    GRADE_ORDER,
    ingredients.map((i) => i.evidence.grade),
  );
  const gaps = gapSummary(report);
  const flagged = formulation.ruleResults.filter(
    (r) => r.result === "flag",
  ).length;
  const notAssessed = formulation.ruleResults.filter(
    (r) => r.result === "not_assessed",
  ).length;

  return (
    <section aria-labelledby="overview-heading" className="flex flex-col gap-4">
      <div className="grid gap-4 lg:grid-cols-[1fr_18rem]">
        <div className="flex flex-col gap-6 rounded-xl border border-border bg-card p-5 md:p-6">
          <div className="flex items-start gap-4">
            <CategoryIcon category={meta.category} className="size-11" />
            <div className="flex min-w-0 flex-col gap-3">
              <h2
                id="overview-heading"
                className="text-xs font-semibold tracking-wide text-muted-foreground uppercase"
              >
                Executive summary
              </h2>
              <p className="text-base leading-relaxed font-medium text-pretty text-foreground md:text-lg">
                {summary.shortAnswer}
              </p>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm text-muted-foreground">
                  Highest finding level:
                </span>
                <ConcernBadge level={summary.overallConcern} />
              </div>
            </div>
          </div>
          <div className="grid gap-6 border-t border-border pt-5 md:grid-cols-2">
            <div className="flex flex-col gap-3">
              <SubHeading aside={`${summary.keyFindings.length}`}>
                Key findings
              </SubHeading>
              <ul className="flex flex-col gap-3">
                {summary.keyFindings.map((c) => (
                  <li key={c.id} className="flex gap-2.5">
                    <span
                      className="mt-2 size-1.5 shrink-0 rounded-full bg-primary"
                      aria-hidden="true"
                    />
                    <ClaimText claim={c} />
                  </li>
                ))}
              </ul>
            </div>
            <div className="flex flex-col gap-3">
              <SubHeading aside={`${summary.topPrecautions.length}`}>
                Top precautions
              </SubHeading>
              {summary.topPrecautions.length ? (
                <ul className="flex flex-col gap-3">
                  {summary.topPrecautions.map((c) => (
                    <li key={c.id} className="flex gap-2.5">
                      <span
                        className="mt-2 size-1.5 shrink-0 rounded-full bg-warning"
                        aria-hidden="true"
                      />
                      <ClaimText claim={c} />
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted-foreground">
                  No precautions were retrieved.
                </p>
              )}
            </div>
          </div>
        </div>

        <aside
          aria-labelledby="scope-heading"
          className="flex flex-col gap-4 rounded-xl border border-border bg-card p-5 md:p-6"
        >
          <div className="flex flex-col gap-1">
            <h3 id="scope-heading" className="text-sm font-semibold">
              Scope of analysis
            </h3>
            <p className="text-xs leading-relaxed text-muted-foreground">
              What this report covers and how much of the label was usable.
            </p>
          </div>
          <dl className="flex flex-col divide-y divide-border text-sm">
            <ScopeRow label="Label images" value={inputQuality.imageCount} />
            <ScopeRow
              label="Text coverage"
              value={`${Math.round(inputQuality.regionCoverage * 100)}%`}
            />
            <ScopeRow label="Ingredients analysed" value={ingredients.length} />
            <ScopeRow label="Sources cited" value={report.references.length} />
            <ScopeRow
              label="Rule checks"
              value={`${formulation.ruleResults.length}`}
              detail={`${flagged} flagged · ${notAssessed} not assessed`}
            />
            <ScopeRow
              label="Unreadable regions"
              value={inputQuality.unreadableRegions}
              warn={inputQuality.unreadableRegions > 0}
            />
            <ScopeRow
              label="Unresolved ingredients"
              value={inputQuality.unresolvedIngredients}
              warn={inputQuality.unresolvedIngredients > 0}
            />
          </dl>
          <div className="flex flex-col gap-1.5">
            <div
              className="h-1.5 overflow-hidden rounded-full bg-muted"
              aria-hidden="true"
            >
              <div
                className="h-full bg-primary"
                style={{ width: `${inputQuality.regionCoverage * 100}%` }}
              />
            </div>
            <p className="text-xs text-muted-foreground">
              Share of detected label text that was readable.
            </p>
          </div>
        </aside>
      </div>

      {gaps.total > 0 ? (
        <a
          href="#gaps"
          className="group flex flex-col gap-3 rounded-xl border border-warning/50 bg-warning/10 p-4 transition-colors hover:bg-warning/15 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none md:flex-row md:items-center md:gap-6"
        >
          <span className="flex items-center gap-2 text-sm font-semibold text-warning-foreground">
            <FileWarning className="size-4 shrink-0" aria-hidden="true" />
            Read before relying on this report
          </span>
          <ul className="flex flex-wrap gap-x-5 gap-y-1.5 text-sm text-foreground">
            <GapItem
              icon={TriangleAlert}
              value={gaps.unresolved}
              label="unidentified"
            />
            <GapItem
              icon={CircleDashed}
              value={gaps.insufficient}
              label="insufficient evidence"
            />
            <GapItem
              icon={CircleHelp}
              value={gaps.uncertainClaims}
              label="uncertain claims"
            />
            <GapItem
              icon={CircleDashed}
              value={gaps.emptyTopics}
              label="topics with no data"
            />
          </ul>
          <span className="text-sm font-medium text-warning-foreground underline-offset-4 group-hover:underline md:ml-auto">
            See unknowns
          </span>
        </a>
      ) : null}

      <div className="grid gap-4 md:grid-cols-2">
        <div className="flex flex-col gap-3 rounded-xl border border-border bg-card p-4 md:p-5">
          <div className="flex items-baseline justify-between gap-3">
            <h3 className="text-sm font-semibold">
              Ingredients by finding level
            </h3>
            <span className="font-mono text-xs text-muted-foreground tabular-nums">
              {ingredients.length} total
            </span>
          </div>
          <StackedBar
            label="Ingredients by finding level"
            segments={CONCERN_ORDER.map((k) => ({
              key: k,
              label: CONCERN_META[k].label,
              value: concernCounts[k],
              className: CONCERN_BAR[k],
            }))}
          />
        </div>
        <div className="flex flex-col gap-3 rounded-xl border border-border bg-card p-4 md:p-5">
          <div className="flex items-baseline justify-between gap-3">
            <h3 className="text-sm font-semibold">
              Ingredients by evidence grade
            </h3>
            <span className="font-mono text-xs text-muted-foreground tabular-nums">
              {report.references.length} sources
            </span>
          </div>
          <StackedBar
            label="Ingredients by strongest evidence grade"
            segments={GRADE_ORDER.map((g) => ({
              key: g,
              label: EVIDENCE_GRADE_META[g].label,
              value: gradeCounts[g],
              className: GRADE_BAR[g],
            }))}
          />
        </div>
      </div>
      <p className="text-xs leading-relaxed text-muted-foreground">
        Counts describe what was found, not a safety score. ScanExp does not
        rate or score products, and a finding level is not a statement that an
        ingredient is safe or unsafe for you.
      </p>
    </section>
  );
}

function ScopeRow({
  label,
  value,
  detail,
  warn,
}: {
  label: string;
  value: string | number;
  detail?: string;
  warn?: boolean;
}) {
  return (
    <div className="flex items-baseline justify-between gap-3 py-2 first:pt-0 last:pb-0">
      <dt className="flex flex-col text-muted-foreground">
        {label}
        {detail ? <span className="text-xs">{detail}</span> : null}
      </dt>
      <dd
        className={cn(
          "font-mono tabular-nums",
          warn ? "font-semibold text-warning-foreground" : "text-foreground",
        )}
      >
        {value}
      </dd>
    </div>
  );
}

function GapItem({
  icon: Icon,
  value,
  label,
}: {
  icon: typeof CircleDashed;
  value: number;
  label: string;
}) {
  return (
    <li
      className={cn(
        "flex items-center gap-1.5",
        value === 0 && "text-muted-foreground",
      )}
    >
      <Icon className="size-3.5 text-warning-foreground" aria-hidden="true" />
      <span className="font-mono font-semibold tabular-nums">{value}</span>{" "}
      {label}
    </li>
  );
}
