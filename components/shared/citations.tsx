'use client'

import { createContext, useContext, useMemo, useState } from 'react'
import { ExternalLink, HelpCircle } from 'lucide-react'
import type { Claim, Reference } from '@/lib/api/types'
import { cn } from '@/lib/utils'
import { EvidenceBadge } from '@/components/shared/badges'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'

type CitationContextValue = {
  references: Map<string, Reference>
  open: (citationId: string) => void
}

const CitationContext = createContext<CitationContextValue | null>(null)

export function CitationProvider({ references, children }: { references: Reference[]; children: React.ReactNode }) {
  const [activeId, setActiveId] = useState<string | null>(null)
  const map = useMemo(() => new Map(references.map((r) => [r.citationId, r])), [references])
  const active = activeId ? map.get(activeId) : undefined

  return (
    <CitationContext.Provider value={{ references: map, open: setActiveId }}>
      {children}
      <Sheet open={activeId !== null} onOpenChange={(open) => !open && setActiveId(null)}>
        <SheetContent className="w-full sm:max-w-md">
          {active ? <ReferenceDetail reference={active} /> : null}
        </SheetContent>
      </Sheet>
    </CitationContext.Provider>
  )
}

const SOURCE_KIND_LABELS: Record<string, string> = {
  regulatory: 'Regulatory',
  scientific_research: 'Scientific research',
  authoritative_monograph: 'Authoritative monograph',
  chemical_database: 'Chemical database',
}

function ReferenceDetail({ reference }: { reference: Reference }) {
  const kindLabel = reference.sourceKind ? SOURCE_KIND_LABELS[reference.sourceKind] : null
  return (
    <>
      <SheetHeader>
        <p className="font-mono text-xs text-muted-foreground">[{reference.citationId}]</p>
        <SheetTitle className="text-pretty">{reference.title}</SheetTitle>
        <SheetDescription>
          {reference.source} · {reference.date}
        </SheetDescription>
      </SheetHeader>
      <div className="flex flex-col gap-5 px-4 pb-6">
        <div className="flex flex-wrap items-center gap-2">
          <EvidenceBadge grade={reference.evidenceGrade} />
          {kindLabel ? (
            <span className="rounded-full border border-primary/30 bg-accent px-2 py-0.5 text-xs font-medium text-accent-foreground">
              {kindLabel}
            </span>
          ) : null}
          <span className="rounded-full border border-border px-2 py-0.5 text-xs text-muted-foreground">
            {reference.studyType}
          </span>
        </div>
        <figure className="flex flex-col gap-2">
          <figcaption className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
            Retrieved passage
          </figcaption>
          <blockquote className="border-l-2 border-primary pl-3 text-sm leading-relaxed text-foreground">
            {reference.excerpt}
          </blockquote>
        </figure>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
          <dt className="text-muted-foreground">Identifier</dt>
          <dd className="font-mono text-xs break-all">{reference.identifier}</dd>
          <dt className="text-muted-foreground">Published</dt>
          <dd>{reference.date}</dd>
          {reference.retrievedAt ? (
            <>
              <dt className="text-muted-foreground">Retrieved</dt>
              <dd>{reference.retrievedAt.slice(0, 10)}</dd>
            </>
          ) : null}
        </dl>
        {reference.url ? (
          <a
            href={reference.url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 text-sm font-medium text-primary underline-offset-4 hover:underline"
          >
            Open source <ExternalLink className="size-3.5" aria-hidden="true" />
          </a>
        ) : (
          <p className="text-xs text-muted-foreground">No public link for this reference.</p>
        )}
      </div>
    </>
  )
}

export function CitationChip({ citationId }: { citationId: string }) {
  const ctx = useContext(CitationContext)
  const ref = ctx?.references.get(citationId)
  return (
    <button
      type="button"
      onClick={() => ctx?.open(citationId)}
      disabled={!ref}
      className="mx-0.5 inline-flex h-5 items-center rounded border border-primary/25 bg-accent px-1.5 align-baseline font-mono text-[11px] font-medium text-accent-foreground transition-colors hover:border-primary hover:bg-primary hover:text-primary-foreground disabled:opacity-50"
      aria-label={ref ? `Open reference ${citationId}: ${ref.title}` : `Reference ${citationId} unavailable`}
    >
      {citationId}
    </button>
  )
}

export function ClaimText({ claim, className }: { claim: Claim; className?: string }) {
  return (
    <p className={cn('text-sm leading-relaxed text-pretty text-foreground', className)}>
      {claim.text}
      {claim.certainty === 'uncertain' ? (
        <span className="ml-1.5 inline-flex items-center gap-1 align-baseline text-xs text-muted-foreground">
          <HelpCircle className="size-3" aria-hidden="true" />
          uncertain
        </span>
      ) : null}
      {claim.citationIds.length > 0 ? (
        <span className="ml-1 whitespace-nowrap">
          {claim.citationIds.map((id) => (
            <CitationChip key={id} citationId={id} />
          ))}
        </span>
      ) : (
        <span className="ml-1.5 text-xs text-muted-foreground">(derived from label)</span>
      )}
    </p>
  )
}
