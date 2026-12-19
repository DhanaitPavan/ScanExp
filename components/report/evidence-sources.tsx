"use client";

import type { Report } from "@/lib/api/types";
import { EVIDENCE_GRADE_META } from "@/lib/constants";
import { cn } from "@/lib/utils";
import { EvidenceBadge } from "@/components/shared/badges";
import { CitationChip } from "@/components/shared/citations";
import { SubHeading } from "@/components/report/report-section";
import {
  GRADE_BAR,
  GRADE_ORDER,
  citationUsage,
  referencesByGrade,
} from "@/components/report/report-utils";

export function EvidenceSources({ report }: { report: Report }) {
  const byGrade = referencesByGrade(report.references);
  const max = Math.max(1, ...Object.values(byGrade));
  const usage = citationUsage(report);
  const refs = [...report.references].sort(
    (a, b) =>
      GRADE_ORDER.indexOf(a.evidenceGrade) -
      GRADE_ORDER.indexOf(b.evidenceGrade),
  );

  return (
    <>
      <div className="grid gap-5 md:grid-cols-[1fr_1fr]">
        <div className="flex flex-col gap-3">
          <SubHeading>Sources by evidence grade</SubHeading>
          <ul className="flex flex-col gap-2">
            {GRADE_ORDER.map((g) => (
              <li
                key={g}
                className="grid grid-cols-[5.5rem_1fr_1.5rem] items-center gap-3 text-sm"
              >
                <span className="text-muted-foreground">
                  {EVIDENCE_GRADE_META[g].label}
                </span>
                <span
                  className="h-2 overflow-hidden rounded-full bg-muted"
                  aria-hidden="true"
                >
                  <span
                    className={cn("block h-full rounded-full", GRADE_BAR[g])}
                    style={{ width: `${(byGrade[g] / max) * 100}%` }}
                  />
                </span>
                <span className="text-right font-mono text-xs tabular-nums">
                  {byGrade[g]}
                </span>
              </li>
            ))}
          </ul>
        </div>
        <div className="flex flex-col gap-2">
          <SubHeading>How grades are assigned</SubHeading>
          <dl className="flex flex-col gap-1.5 text-sm">
            {GRADE_ORDER.map((g) => (
              <div key={g} className="flex gap-2">
                <dt className="w-20 shrink-0 font-medium">
                  {EVIDENCE_GRADE_META[g].label}
                </dt>
                <dd className="leading-relaxed text-muted-foreground">
                  {EVIDENCE_GRADE_META[g].description}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      </div>

      <div className="flex flex-col gap-2">
        <SubHeading>Citations</SubHeading>
        <ol className="flex flex-col divide-y divide-border rounded-lg border border-border">
          {refs.map((r) => {
            const usedBy = [...(usage.get(r.citationId) ?? [])];
            return (
              <li
                key={r.citationId}
                className="flex flex-col gap-2 p-3 md:flex-row md:gap-4"
              >
                <span className="shrink-0 md:w-20">
                  <CitationChip citationId={r.citationId} />
                </span>
                <div className="flex min-w-0 flex-1 flex-col gap-1.5">
                  <span className="text-sm font-medium text-pretty">
                    {r.title}
                  </span>
                  <span className="text-xs text-muted-foreground">
                    {r.source} · {r.date} ·{" "}
                    <span className="font-mono break-all">{r.identifier}</span>
                  </span>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <EvidenceBadge grade={r.evidenceGrade} />
                    <span className="rounded-full border border-border px-2 py-0.5 text-xs text-muted-foreground">
                      {r.studyType}
                    </span>
                  </div>
                  {usedBy.length ? (
                    <span className="text-xs text-muted-foreground">
                      Cited for: {usedBy.join(", ")}
                    </span>
                  ) : null}
                </div>
              </li>
            );
          })}
        </ol>
      </div>
    </>
  );
}
