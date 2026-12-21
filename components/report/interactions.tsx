import type { Report } from "@/lib/api/types";
import { ClaimText } from "@/components/shared/citations";
import { EmptyNote, SubHeading } from "@/components/report/report-section";
import { sortIngredients } from "@/components/report/report-utils";

export function Interactions({ report }: { report: Report }) {
  const sorted = sortIngredients(report.ingredients);
  const withData = sorted.filter((i) => i.facets.interactions.length > 0);
  const without = sorted.filter((i) => i.facets.interactions.length === 0);

  return (
    <>
      <div className="flex flex-col gap-2">
        <SubHeading>Between ingredients in this product</SubHeading>
        {report.formulation.interactions.length ? (
          report.formulation.interactions.map((c) => (
            <ClaimText key={c.id} claim={c} />
          ))
        ) : (
          <EmptyNote>
            No interaction between the identified ingredients was retrieved.
          </EmptyNote>
        )}
      </div>

      <div className="flex flex-col gap-2">
        <SubHeading>With medicines, conditions or other products</SubHeading>
        {withData.length ? (
          <ul className="flex flex-col divide-y divide-border rounded-lg border border-border">
            {withData.map((ing) => (
              <li key={`${ing.canonicalId}-${ing.position}`} className="flex flex-col gap-1.5 p-3">
                <span className="text-sm font-medium">{ing.name}</span>
                {ing.facets.interactions.map((c) => (
                  <ClaimText key={c.id} claim={c} />
                ))}
              </li>
            ))}
          </ul>
        ) : null}
        {without.length ? (
          <EmptyNote>
            No interaction data retrieved for{" "}
            {without.length === sorted.length
              ? "any ingredient"
              : without.map((i) => i.name).join(", ")}
            . Absence of data does not mean no interactions exist — check with a
            pharmacist if you take medicines.
          </EmptyNote>
        ) : null}
      </div>
    </>
  );
}
