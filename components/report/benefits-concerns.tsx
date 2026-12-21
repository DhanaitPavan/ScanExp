import { HeartPulse, ShieldAlert } from "lucide-react";
import type { IngredientReport } from "@/lib/api/types";
import { ConcernBadge } from "@/components/shared/badges";
import { ClaimText } from "@/components/shared/citations";
import { EmptyNote } from "@/components/report/report-section";
import {
  type FacetKey,
  claimsFor,
  sortIngredients,
} from "@/components/report/report-utils";

const BENEFIT_FACETS: FacetKey[] = ["benefits"];
const CONCERN_FACETS: FacetKey[] = ["sideEffects", "toxicity", "precautions"];

export function BenefitsConcerns({
  ingredients,
}: {
  ingredients: IngredientReport[];
}) {
  const sorted = sortIngredients(ingredients);
  return (
    <>
      <p className="text-sm leading-relaxed text-muted-foreground">
        Only claims retrieved from cited sources are shown. Ingredients with
        nothing retrieved are listed as gaps rather than assumed to be
        beneficial or harmless.
      </p>
      <ClaimBalance ingredients={sorted} />
      <div className="grid gap-4 lg:grid-cols-2">
        <Column
          title="Reported benefits"
          icon={
            <HeartPulse className="size-4 text-primary" aria-hidden="true" />
          }
          ingredients={sorted}
          facets={BENEFIT_FACETS}
          emptyLabel="No benefit evidence retrieved"
        />
        <Column
          title="Potential health concerns"
          icon={
            <ShieldAlert
              className="size-4 text-warning-foreground"
              aria-hidden="true"
            />
          }
          ingredients={sorted}
          facets={CONCERN_FACETS}
          emptyLabel="No concern evidence retrieved"
          showLevel
        />
      </div>
    </>
  );
}

/** Diverging bar of cited claim counts per ingredient. Counts only; not a weighting of risk vs. benefit. */
function ClaimBalance({ ingredients }: { ingredients: IngredientReport[] }) {
  const rows = ingredients.map((ing) => ({
    ing,
    benefits: claimsFor(ing, BENEFIT_FACETS).length,
    concerns: claimsFor(ing, CONCERN_FACETS).length,
  }));
  const max = Math.max(1, ...rows.flatMap((r) => [r.benefits, r.concerns]));
  return (
    <figure className="flex flex-col gap-3 rounded-lg border border-border bg-background p-4">
      <figcaption className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="text-sm font-semibold">Cited claims per ingredient</span>
        <span className="text-xs text-muted-foreground">
          Number of retrieved claims, not their strength or importance
        </span>
      </figcaption>
      <table className="w-full text-sm">
        <thead className="sr-only">
          <tr>
            <th>Ingredient</th>
            <th>Concern claims</th>
            <th>Benefit claims</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(({ ing, benefits, concerns }) => (
            <tr key={`${ing.canonicalId}-${ing.position}`}>
              <th
                scope="row"
                className="w-32 min-w-32 py-1 pr-3 text-left text-xs font-normal text-foreground sm:w-52 sm:min-w-52"
              >
                <span className="line-clamp-1">{ing.name}</span>
              </th>
              <td className="w-1/2 py-1">
                <div className="flex items-center justify-end gap-1.5">
                  <span className="font-mono text-xs text-muted-foreground tabular-nums">
                    {concerns || ""}
                  </span>
                  <span
                    className="h-3 rounded-l-sm bg-warning"
                    style={{ width: `${(concerns / max) * 100}%` }}
                  />
                </div>
              </td>
              <td className="w-1/2 border-l border-border py-1">
                <div className="flex items-center gap-1.5">
                  <span
                    className="h-3 rounded-r-sm bg-primary"
                    style={{ width: `${(benefits / max) * 100}%` }}
                  />
                  <span className="font-mono text-xs text-muted-foreground tabular-nums">
                    {benefits || ""}
                  </span>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <div
        className="flex justify-center gap-5 text-xs text-muted-foreground"
        aria-hidden="true"
      >
        <span className="flex items-center gap-1.5">
          <span className="size-2 rounded-full bg-warning" /> Concern claims
        </span>
        <span className="flex items-center gap-1.5">
          <span className="size-2 rounded-full bg-primary" /> Benefit claims
        </span>
      </div>
    </figure>
  );
}

function Column({
  title,
  icon,
  ingredients,
  facets,
  emptyLabel,
  showLevel,
}: {
  title: string;
  icon: React.ReactNode;
  ingredients: IngredientReport[];
  facets: FacetKey[];
  emptyLabel: string;
  showLevel?: boolean;
}) {
  const withClaims = ingredients.filter((i) => claimsFor(i, facets).length > 0);
  const without = ingredients.filter((i) => claimsFor(i, facets).length === 0);
  return (
    <div className="flex flex-col gap-3 rounded-lg border border-border bg-background p-4">
      <h3 className="flex items-center gap-2 text-sm font-semibold">
        {icon}
        {title}
        <span className="font-mono text-xs font-normal text-muted-foreground tabular-nums">
          {withClaims.length}/{ingredients.length}
        </span>
      </h3>
      <ul className="flex flex-col divide-y divide-border">
        {withClaims.map((ing) => (
          <li
            key={`${ing.canonicalId}-${ing.position}`}
            className="flex flex-col gap-2 py-3 first:pt-0"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-sm font-medium">{ing.name}</span>
              {showLevel ? (
                <ConcernBadge
                  level={ing.concernLevel}
                  size="sm"
                  interactive={false}
                />
              ) : null}
            </div>
            {claimsFor(ing, facets).map((c) => (
              <ClaimText
                key={c.id}
                claim={c}
                className="text-muted-foreground"
              />
            ))}
          </li>
        ))}
      </ul>
      {without.length ? (
        <EmptyNote>
          {emptyLabel}: {without.map((i) => i.name).join(", ")}.
        </EmptyNote>
      ) : null}
    </div>
  );
}
