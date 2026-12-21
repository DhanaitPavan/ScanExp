import { CircleDashed, CircleHelp, TriangleAlert } from "lucide-react";
import type { Report } from "@/lib/api/types";
import { FACET_LABELS } from "@/lib/constants";
import { cn } from "@/lib/utils";
import { SubHeading } from "@/components/report/report-section";
import {
  type FacetKey,
  sortIngredients,
} from "@/components/report/report-utils";

const FACETS = Object.keys(FACET_LABELS) as FacetKey[];
const SHORT: Record<FacetKey, string> = {
  benefits: "Benefits",
  sideEffects: "Side effects",
  toxicity: "Toxicity",
  exposure: "Exposure",
  interactions: "Interactions",
  naturalSources: "Sources",
  alternatives: "Alternatives",
  precautions: "Precautions",
};

export function EvidenceGaps({ report }: { report: Report }) {
  const sorted = sortIngredients(report.ingredients);
  const unresolved = sorted.filter(
    (i) =>
      i.canonicalId.startsWith("unresolved") ||
      i.evidence.confidence === "Unresolved",
  );
  const insufficient = sorted.filter(
    (i) => i.concernLevel === "insufficient" && !unresolved.includes(i),
  );
  const uncertainClaims = sorted.reduce(
    (n, i) =>
      n +
      Object.values(i.facets)
        .flat()
        .filter((c) => c.certainty === "uncertain").length,
    0,
  );

  return (
    <>
      <div className="grid gap-3 sm:grid-cols-3">
        <Callout
          icon={<TriangleAlert className="size-4" aria-hidden="true" />}
          tone="warning"
          title={`${unresolved.length} unidentified`}
          body={
            unresolved.length
              ? unresolved.map((i) => i.name).join(", ")
              : "Every ingredient was identified."
          }
        />
        <Callout
          icon={<CircleDashed className="size-4" aria-hidden="true" />}
          tone="muted"
          title={`${insufficient.length} with insufficient evidence`}
          body={
            insufficient.length
              ? insufficient.map((i) => i.name).join(", ")
              : "None."
          }
        />
        <Callout
          icon={<CircleHelp className="size-4" aria-hidden="true" />}
          tone="muted"
          title={`${uncertainClaims} uncertain claims`}
          body="Marked “uncertain” wherever they appear in this report."
        />
      </div>

      <div className="flex flex-col gap-2">
        <SubHeading>Evidence coverage</SubHeading>
        <p className="text-xs text-muted-foreground">
          Filled cells show how many cited claims were retrieved for each topic.
          Empty cells are data gaps.
        </p>
        <div className="overflow-x-auto rounded-lg border border-border">
          <table className="w-full min-w-[40rem] border-collapse text-xs">
            <caption className="sr-only">
              Number of cited claims per ingredient and topic
            </caption>
            <thead>
              <tr className="bg-muted/50">
                <th
                  scope="col"
                  className="sticky left-0 bg-muted px-3 py-2 text-left font-medium"
                >
                  Ingredient
                </th>
                {FACETS.map((f) => (
                  <th
                    key={f}
                    scope="col"
                    className="px-2 py-2 text-center font-medium text-muted-foreground"
                  >
                    {SHORT[f]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {sorted.map((ing) => (
                <tr key={`${ing.canonicalId}-${ing.position}`} className="border-t border-border">
                  <th
                    scope="row"
                    className="sticky left-0 max-w-40 truncate bg-card px-3 py-2 text-left font-medium"
                  >
                    {ing.name}
                  </th>
                  {FACETS.map((f) => {
                    const n = ing.facets[f].length;
                    return (
                      <td key={f} className="px-1 py-1.5 text-center">
                        <span
                          className={cn(
                            "mx-auto flex size-7 items-center justify-center rounded-md font-mono tabular-nums",
                            n > 0
                              ? "bg-primary/15 text-foreground"
                              : "border border-dashed border-border text-muted-foreground",
                          )}
                        >
                          {n > 0 ? n : <span aria-label="No data">–</span>}
                        </span>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="grid gap-5 md:grid-cols-2">
        <div className="flex flex-col gap-2">
          <SubHeading>Stated data gaps</SubHeading>
          <ul className="flex flex-col gap-2">
            {sorted
              .filter((i) => i.dataGaps.length)
              .map((ing) => (
                <li key={`${ing.canonicalId}-${ing.position}`} className="flex flex-col gap-1">
                  <span className="text-sm font-medium">{ing.name}</span>
                  <span className="flex flex-wrap gap-1.5">
                    {ing.dataGaps.map((g) => (
                      <span
                        key={g}
                        className="rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground"
                      >
                        {g}
                      </span>
                    ))}
                  </span>
                </li>
              ))}
          </ul>
        </div>
        <div className="flex flex-col gap-2">
          <SubHeading>Report limitations</SubHeading>
          <ul className="flex list-disc flex-col gap-2 pl-5 text-sm leading-relaxed">
            {report.limitations.map((l) => (
              <li key={l}>{l}</li>
            ))}
          </ul>
        </div>
      </div>
    </>
  );
}

function Callout({
  icon,
  title,
  body,
  tone,
}: {
  icon: React.ReactNode;
  title: string;
  body: string;
  tone: "warning" | "muted";
}) {
  return (
    <div
      className={cn(
        "flex flex-col gap-1 rounded-lg border p-3",
        tone === "warning"
          ? "border-warning/50 bg-warning/10"
          : "border-border bg-muted/50",
      )}
    >
      <span
        className={cn(
          "flex items-center gap-1.5 text-sm font-semibold",
          tone === "warning" ? "text-warning-foreground" : "text-foreground",
        )}
      >
        {icon}
        {title}
      </span>
      <span className="text-sm leading-relaxed text-muted-foreground">
        {body}
      </span>
    </div>
  );
}
