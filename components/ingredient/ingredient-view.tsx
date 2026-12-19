'use client'

import { useRouter } from 'next/navigation'
import { ArrowLeft } from 'lucide-react'
import { CATEGORY_META } from '@/lib/constants'
import { useIngredient } from '@/lib/data/hooks'
import { EvidenceBadge } from '@/components/shared/badges'
import { CitationChip, CitationProvider, ClaimText } from '@/components/shared/citations'
import { PageHeader } from '@/components/shared/page-header'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'

export function IngredientView({ canonicalId }: { canonicalId: string }) {
  const router = useRouter()
  const { data, isLoading, error } = useIngredient(canonicalId)

  if (isLoading) return <Skeleton className="h-96 w-full" />
  if (error || !data) {
    return (
      <div className="flex flex-col gap-2">
        <h1 className="text-xl font-semibold">Ingredient not found</h1>
        <p className="text-sm text-muted-foreground">No ingredient matches this identifier.</p>
      </div>
    )
  }

  const identifiers = Object.entries(data.identifiers).filter(([, v]) => v) as [string, string][]

  return (
    <CitationProvider references={data.references}>
      <PageHeader
        eyebrow={
          <button type="button" onClick={() => router.back()} className="inline-flex items-center gap-1 hover:text-foreground">
            <ArrowLeft className="size-3.5" aria-hidden="true" /> Back
          </button>
        }
        title={data.name}
        description={data.description}
      />

      <div className="grid gap-6 lg:grid-cols-[1fr_18rem]">
        <div className="flex flex-col gap-6">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between gap-3">
              <CardTitle className="text-base">Health evidence</CardTitle>
              <EvidenceBadge grade={data.evidence.grade} />
            </CardHeader>
            <CardContent className="flex flex-col gap-3">
              {data.health.map((c) => (
                <ClaimText key={c.id} claim={c} />
              ))}
              <p className="text-xs text-muted-foreground">{data.evidence.confidence}</p>
            </CardContent>
          </Card>
          {data.warnings.length ? (
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Warnings & precautions</CardTitle>
              </CardHeader>
              <CardContent className="flex flex-col gap-3">
                {data.warnings.map((c) => (
                  <ClaimText key={c.id} claim={c} />
                ))}
              </CardContent>
            </Card>
          ) : null}
          {data.dataGaps.length ? (
            <div className="rounded-xl border border-dashed border-border p-4">
              <h2 className="text-xs font-medium tracking-wide text-muted-foreground uppercase">Data gaps</h2>
              <ul className="mt-2 flex flex-col gap-1 text-sm leading-relaxed text-muted-foreground">
                {data.dataGaps.map((g) => (
                  <li key={g}>{g}</li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>

        <Card className="h-fit">
          <CardContent className="flex flex-col gap-5 text-sm">
            <Field label="Identifiers">
              <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
                {identifiers.map(([k, v]) => (
                  <div key={k} className="contents">
                    <dt className="text-muted-foreground uppercase">{k === 'eNumber' ? 'E' : k}</dt>
                    <dd className="font-mono text-xs break-all">{v}</dd>
                  </div>
                ))}
              </dl>
            </Field>
            <Field label="Functions">{data.functions.join(', ')}</Field>
            {data.synonyms.length ? <Field label="Also known as">{data.synonyms.join(', ')}</Field> : null}
            <Field label="Found in">{data.categories.map((c) => CATEGORY_META[c].short).join(', ')}</Field>
            <Field label="Sources">
              <span className="flex flex-wrap gap-1">
                {data.references.map((r) => (
                  <CitationChip key={r.citationId} citationId={r.citationId} />
                ))}
              </span>
            </Field>
          </CardContent>
        </Card>
      </div>
    </CitationProvider>
  )
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-xs font-medium tracking-wide text-muted-foreground uppercase">{label}</span>
      <div className="leading-relaxed">{children}</div>
    </div>
  )
}
