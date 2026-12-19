"use client";

import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
} from "react";
import { ChevronDown, type LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";

type ExpansionValue = {
  isOpen: (id: string) => boolean;
  setOpen: (id: string, open: boolean) => void;
  expandAll: () => void;
  collapseAll: () => void;
  allOpen: boolean;
};

const ExpansionContext = createContext<ExpansionValue | null>(null);

export function ReportExpansionProvider({
  sectionIds,
  defaultOpenIds,
  children,
}: {
  sectionIds: string[];
  defaultOpenIds: string[];
  children: React.ReactNode;
}) {
  const [open, setOpenIds] = useState<Set<string>>(
    () => new Set(defaultOpenIds),
  );

  const setOpen = useCallback((id: string, next: boolean) => {
    setOpenIds((prev) => {
      if (prev.has(id) === next) return prev;
      const copy = new Set(prev);
      if (next) copy.add(id);
      else copy.delete(id);
      return copy;
    });
  }, []);

  const value = useMemo<ExpansionValue>(
    () => ({
      isOpen: (id) => open.has(id),
      setOpen,
      expandAll: () => setOpenIds(new Set(sectionIds)),
      collapseAll: () => setOpenIds(new Set()),
      allOpen: sectionIds.every((id) => open.has(id)),
    }),
    [open, sectionIds, setOpen],
  );

  return (
    <ExpansionContext.Provider value={value}>
      {children}
    </ExpansionContext.Provider>
  );
}

export function useReportExpansion() {
  return useContext(ExpansionContext);
}

export function ReportSection({
  id,
  number,
  icon: Icon,
  title,
  description,
  meta,
  defaultOpen = true,
  children,
  className,
}: {
  id: string;
  number?: number;
  icon: LucideIcon;
  title: string;
  description?: string;
  meta?: React.ReactNode;
  defaultOpen?: boolean;
  children: React.ReactNode;
  className?: string;
}) {
  const ctx = useReportExpansion();
  const [localOpen, setLocalOpen] = useState(defaultOpen);
  const open = ctx ? ctx.isOpen(id) : localOpen;
  const headingId = `${id}-heading`;

  return (
    <section
      id={id}
      aria-labelledby={headingId}
      className="scroll-mt-28 lg:scroll-mt-20"
    >
      <Collapsible
        open={open}
        onOpenChange={(next) =>
          ctx ? ctx.setOpen(id, next) : setLocalOpen(next)
        }
        className="rounded-xl border border-border bg-card text-card-foreground"
      >
        <CollapsibleTrigger className="group flex w-full items-start gap-4 rounded-xl p-4 text-left outline-none focus-visible:ring-2 focus-visible:ring-ring md:p-5">
          <span className="flex size-10 shrink-0 items-center justify-center rounded-lg border border-border bg-muted text-foreground">
            <Icon className="size-4" aria-hidden="true" />
          </span>
          <span className="flex min-w-0 flex-1 flex-col gap-1">
            {number !== undefined ? (
              <span className="font-mono text-[11px] tracking-wider text-muted-foreground uppercase">
                Section {number}
              </span>
            ) : null}
            <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <h2
                id={headingId}
                className="text-base font-semibold text-foreground md:text-lg"
              >
                {title}
              </h2>
              {meta}
            </span>
            {description ? (
              <span className="max-w-3xl text-sm leading-relaxed text-pretty text-muted-foreground">
                {description}
              </span>
            ) : null}
          </span>
          <span className="mt-1 flex items-center gap-1.5 text-xs text-muted-foreground">
            <span className="hidden sm:inline">
              {open ? "Collapse" : "Expand"}
            </span>
            <ChevronDown
              className="size-4 shrink-0 transition-transform group-data-[panel-open]:rotate-180"
              aria-hidden="true"
            />
          </span>
        </CollapsibleTrigger>
        <CollapsibleContent>
          <div
            className={cn(
              "flex flex-col gap-6 border-t border-border p-4 md:p-6",
              className,
            )}
          >
            {children}
          </div>
        </CollapsibleContent>
      </Collapsible>
    </section>
  );
}

export function SectionCount({
  children,
  tone = "muted",
}: {
  children: React.ReactNode;
  tone?: "muted" | "warning";
}) {
  return (
    <span
      className={cn(
        "inline-flex h-5 items-center rounded-full px-2 font-mono text-xs tabular-nums",
        tone === "warning"
          ? "bg-warning/20 text-warning-foreground"
          : "bg-muted text-muted-foreground",
      )}
    >
      {children}
    </span>
  );
}

export function SubHeading({
  children,
  aside,
}: {
  children: React.ReactNode;
  aside?: React.ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-2">
      <h3 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
        {children}
      </h3>
      {aside ? (
        <span className="text-xs text-muted-foreground">{aside}</span>
      ) : null}
    </div>
  );
}

export function EmptyNote({ children }: { children: React.ReactNode }) {
  return (
    <p className="rounded-lg border border-dashed border-border px-3 py-2 text-sm leading-relaxed text-muted-foreground">
      {children}
    </p>
  );
}

/** Explanatory note shown at the top of sections to clarify what the data does and does not mean. */
export function MethodNote({ children }: { children: React.ReactNode }) {
  return (
    <p className="rounded-lg bg-muted/60 px-3 py-2.5 text-sm leading-relaxed text-pretty text-muted-foreground">
      {children}
    </p>
  );
}

/** Horizontal stacked bar. Segments are counts, never scores. */
export function StackedBar({
  label,
  segments,
}: {
  label: string;
  segments: { key: string; label: string; value: number; className: string }[];
}) {
  const total = segments.reduce((sum, s) => sum + s.value, 0);
  const visible = segments.filter((s) => s.value > 0);
  return (
    <figure className="flex flex-col gap-3">
      <div
        role="img"
        aria-label={`${label}: ${visible.map((s) => `${s.value} ${s.label}`).join(", ") || "none"}`}
        className="flex h-2.5 w-full gap-0.5 overflow-hidden rounded-full bg-muted"
      >
        {visible.map((s) => (
          <span
            key={s.key}
            className={cn("h-full", s.className)}
            style={{ width: `${(s.value / total) * 100}%` }}
          />
        ))}
      </div>
      <figcaption className="sr-only">{label}</figcaption>
      <ul
        className="flex flex-wrap gap-x-4 gap-y-1.5 text-xs text-muted-foreground"
        aria-hidden="true"
      >
        {segments.map((s) => (
          <li
            key={s.key}
            className={cn(
              "flex items-center gap-1.5",
              s.value === 0 && "opacity-50",
            )}
          >
            <span className={cn("size-2 rounded-full", s.className)} />
            {s.label}
            <span className="font-mono text-foreground tabular-nums">
              {s.value}
            </span>
          </li>
        ))}
      </ul>
    </figure>
  );
}
