"use client";

import { useEffect, useState } from "react";
import { ChevronsDownUp, ChevronsUpDown } from "lucide-react";
import { cn } from "@/lib/utils";
import { useReportExpansion } from "@/components/report/report-section";

export type NavItem = {
  id: string;
  label: string;
  count?: number;
  warn?: boolean;
};

function useActiveSection(ids: string[]) {
  const [active, setActive] = useState(ids[0]);
  const key = ids.join("|");
  useEffect(() => {
    const elements = key
      .split("|")
      .map((id) => document.getElementById(id))
      .filter((el): el is HTMLElement => el !== null);
    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((e) => e.isIntersecting)
          .sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
        if (visible[0]) setActive(visible[0].target.id);
      },
      { rootMargin: "-15% 0px -70% 0px" },
    );
    for (const el of elements) observer.observe(el);
    return () => observer.disconnect();
  }, [key]);
  return active;
}

function useOpenOnNavigate() {
  const ctx = useReportExpansion();
  return (id: string) => ctx?.setOpen(id, true);
}

export function ExpandToggle({ className }: { className?: string }) {
  const ctx = useReportExpansion();
  if (!ctx) return null;
  const Icon = ctx.allOpen ? ChevronsDownUp : ChevronsUpDown;
  return (
    <button
      type="button"
      onClick={ctx.allOpen ? ctx.collapseAll : ctx.expandAll}
      className={cn(
        "inline-flex h-8 items-center gap-1.5 rounded-md px-2 text-sm text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none",
        className,
      )}
    >
      <Icon className="size-4" aria-hidden="true" />
      {ctx.allOpen ? "Collapse all" : "Expand all"}
    </button>
  );
}

/** Sticky sidebar table of contents for large screens. */
export function ReportToc({ items }: { items: NavItem[] }) {
  const active = useActiveSection(items.map((i) => i.id));
  const openSection = useOpenOnNavigate();
  return (
    <nav
      aria-label="Report contents"
      className="sticky top-6 hidden flex-col gap-3 xl:flex print:hidden"
    >
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
          Contents
        </p>
      </div>
      <ol className="flex flex-col border-l border-border">
        {items.map((item, index) => {
          const isActive = item.id === active;
          return (
            <li key={item.id}>
              <a
                href={`#${item.id}`}
                onClick={() => openSection(item.id)}
                aria-current={isActive ? "location" : undefined}
                className={cn(
                  "-ml-px flex items-center gap-2 border-l-2 py-1.5 pr-2 pl-3 text-sm transition-colors focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none",
                  isActive
                    ? "border-primary font-medium text-foreground"
                    : "border-transparent text-muted-foreground hover:text-foreground",
                )}
              >
                <span className="w-4 shrink-0 font-mono text-[11px] text-muted-foreground tabular-nums">
                  {index + 1}
                </span>
                <span className="flex-1 leading-snug">{item.label}</span>
                {item.count !== undefined ? (
                  <span
                    className={cn(
                      "font-mono text-xs tabular-nums",
                      item.warn && item.count > 0
                        ? "text-warning-foreground"
                        : "text-muted-foreground",
                    )}
                  >
                    {item.count}
                  </span>
                ) : null}
              </a>
            </li>
          );
        })}
      </ol>
      <ExpandToggle className="-ml-2 self-start" />
    </nav>
  );
}

/** Horizontal sticky section pills for small and medium screens. */
export function ReportNav({ items }: { items: NavItem[] }) {
  const openSection = useOpenOnNavigate();
  return (
    <nav
      aria-label="Report sections"
      className="sticky top-14 z-20 -mx-4 border-b border-border bg-background/90 px-4 py-2 backdrop-blur md:-mx-8 md:px-8 lg:top-0 xl:hidden print:hidden"
    >
      <ul className="flex gap-1.5 overflow-x-auto [scrollbar-width:none]">
        {items.map((item) => (
          <li key={item.id} className="shrink-0">
            <a
              href={`#${item.id}`}
              onClick={() => openSection(item.id)}
              className="inline-flex h-8 items-center gap-1.5 rounded-full border border-border bg-card px-3 text-sm text-muted-foreground transition-colors hover:border-primary/40 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
            >
              {item.label}
              {item.count !== undefined ? (
                <span className="font-mono text-xs tabular-nums">
                  {item.count}
                </span>
              ) : null}
            </a>
          </li>
        ))}
      </ul>
    </nav>
  );
}
