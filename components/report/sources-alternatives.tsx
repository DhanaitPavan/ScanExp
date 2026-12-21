import type { Claim, IngredientReport } from "@/lib/api/types";
import { ClaimText } from "@/components/shared/citations";
import { sortIngredients } from "@/components/report/report-utils";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

export function SourcesAlternatives({
  ingredients,
}: {
  ingredients: IngredientReport[];
}) {
  const sorted = sortIngredients(ingredients);
  return (
    <>
      <p className="text-sm leading-relaxed text-muted-foreground">
        Alternatives are listed only when a source supports them. ScanExp does
        not recommend swaps on its own.
      </p>

      <ul className="flex flex-col gap-3 md:hidden">
        {sorted.map((ing) => (
          <li
            key={`${ing.canonicalId}-${ing.position}`}
            className="flex flex-col gap-3 rounded-lg border border-border p-3"
          >
            <span className="text-sm font-medium">{ing.name}</span>
            <Field label="Natural sources" claims={ing.facets.naturalSources} />
            <Field label="Alternatives" claims={ing.facets.alternatives} />
          </li>
        ))}
      </ul>

      <div className="hidden overflow-x-auto rounded-lg border border-border md:block">
        <Table>
          <TableHeader>
            <TableRow className="bg-muted/50">
              <TableHead className="w-56">Ingredient</TableHead>
              <TableHead>Natural sources</TableHead>
              <TableHead>Evidence-supported alternatives</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {sorted.map((ing) => (
              <TableRow key={`${ing.canonicalId}-${ing.position}`}>
                <TableCell className="align-top font-medium whitespace-normal">
                  {ing.name}
                </TableCell>
                <TableCell className="align-top whitespace-normal">
                  <Claims claims={ing.facets.naturalSources} />
                </TableCell>
                <TableCell className="align-top whitespace-normal">
                  <Claims claims={ing.facets.alternatives} />
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </>
  );
}

function Field({ label, claims }: { label: string; claims: Claim[] }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-xs text-muted-foreground">{label}</span>
      <Claims claims={claims} />
    </div>
  );
}

function Claims({ claims }: { claims: Claim[] }) {
  if (!claims.length)
    return <span className="text-sm text-muted-foreground">Not retrieved</span>;
  return (
    <div className="flex flex-col gap-1">
      {claims.map((c) => (
        <ClaimText key={c.id} claim={c} />
      ))}
    </div>
  );
}
