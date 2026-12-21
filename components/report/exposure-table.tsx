import type {
  Category,
  IngredientReport,
  ParsedIngredient,
} from "@/lib/api/types";
import { CATEGORY_META } from "@/lib/constants";
import { ClaimText } from "@/components/shared/citations";
import {
  matchParsed,
  sortIngredients,
  statedAmount,
} from "@/components/report/report-utils";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

export function ExposureTable({
  ingredients,
  parsed,
  category,
}: {
  ingredients: IngredientReport[];
  parsed?: ParsedIngredient[];
  category: Category;
}) {
  const sorted = sortIngredients(ingredients);
  const rows = sorted.map((ing) => ({
    ing,
    amount: statedAmount(matchParsed(ing, parsed)?.rawText),
  }));
  const statedCount = rows.filter((r) => r.amount).length;

  return (
    <>
      <div className="flex flex-col gap-1 rounded-lg bg-muted/60 p-3 text-sm leading-relaxed">
        <p>
          <span className="font-medium">
            {CATEGORY_META[category].exposure}.
          </span>{" "}
          <span className="text-muted-foreground">
            {CATEGORY_META[category].disclaimer}
          </span>
        </p>
        <p className="text-muted-foreground">
          {statedCount} of {rows.length} ingredients have an amount printed on
          the label. Missing amounts are not estimated.
        </p>
      </div>

      <div className="flex flex-col gap-2">
        <h3 className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
          Label order
        </h3>
        <p className="text-xs text-muted-foreground">
          Ingredients are usually listed in descending order of amount. Bar
          length shows position only, not quantity.
        </p>
        <ol
          className="flex flex-col gap-1.5"
          aria-label="Ingredients in label order"
        >
          {rows.map(({ ing, amount }) => (
            <li
              key={`${ing.canonicalId}-${ing.position}`}
              className="grid grid-cols-[1.25rem_1fr] items-center gap-2 sm:grid-cols-[1.25rem_12rem_1fr]"
            >
              <span className="font-mono text-xs text-muted-foreground tabular-nums">
                {ing.position}
              </span>
              <span className="truncate text-sm">
                {ing.name}
                {amount ? (
                  <span className="ml-1.5 font-mono text-xs text-primary">
                    {amount}
                  </span>
                ) : null}
              </span>
              <span
                className="col-span-2 h-1.5 overflow-hidden rounded-full bg-muted sm:col-span-1"
                aria-hidden="true"
              >
                <span
                  className="block h-full rounded-full bg-primary/60"
                  style={{
                    width: `${((rows.length - ing.position + 1) / rows.length) * 100}%`,
                  }}
                />
              </span>
            </li>
          ))}
        </ol>
      </div>

      <div className="overflow-x-auto rounded-lg border border-border">
        <Table>
          <TableHeader>
            <TableRow className="bg-muted/50">
              <TableHead className="w-10">#</TableHead>
              <TableHead>Ingredient</TableHead>
              <TableHead className="w-28">Stated</TableHead>
              <TableHead className="hidden min-w-72 md:table-cell">
                Exposure evidence
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map(({ ing, amount }) => (
              <TableRow key={`${ing.canonicalId}-${ing.position}`}>
                <TableCell className="align-top font-mono text-xs text-muted-foreground">
                  {ing.position}
                </TableCell>
                <TableCell className="align-top whitespace-normal">
                  <span className="font-medium">{ing.name}</span>
                  <div className="mt-1 flex flex-col gap-1 md:hidden">
                    <ExposureClaims ing={ing} />
                  </div>
                </TableCell>
                <TableCell className="align-top font-mono text-xs">
                  {amount ?? (
                    <span className="text-muted-foreground">Not printed</span>
                  )}
                </TableCell>
                <TableCell className="hidden align-top whitespace-normal md:table-cell">
                  <div className="flex flex-col gap-1">
                    <ExposureClaims ing={ing} />
                  </div>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </>
  );
}

function ExposureClaims({ ing }: { ing: IngredientReport }) {
  if (!ing.facets.exposure.length)
    return (
      <span className="text-sm text-muted-foreground">
        No exposure data retrieved
      </span>
    );
  return ing.facets.exposure.map((c) => <ClaimText key={c.id} claim={c} />);
}
