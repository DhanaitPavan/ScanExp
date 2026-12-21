'use client'

import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { useState } from 'react'
import { ArrowLeft, CircleCheck, CircleHelp, Loader2, Pencil, Search, TriangleAlert } from 'lucide-react'
import { toast } from 'sonner'
import { mutate } from 'swr'
import type { Category, IngredientMatchType, IngredientRole, ParsedIngredient, TextRegion } from '@/lib/api/types'
import { CATEGORIES, CATEGORY_META } from '@/lib/constants'
import { useScan } from '@/lib/data/hooks'
import {
  confirmScanIngredients,
  getScanImagePreviewUrl,
  searchIngredients,
  startAnalysis,
  submitManualText,
  updateRegionText,
  updateScanCategory,
} from '@/lib/api/services'
import { cn } from '@/lib/utils'
import { PageHeader } from '@/components/shared/page-header'
import { Button, buttonVariants } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'

const REGION_LABELS: Record<TextRegion['regionType'], string> = {
  ingredients: 'Ingredients',
  actives: 'Active ingredients',
  supplement_facts: 'Supplement facts',
  nutrition_facts: 'Nutrition facts',
  warnings: 'Warnings',
  directions: 'Directions',
  claims: 'Marketing claims (ignored)',
  noise: 'Other text',
}

const LOW_CONFIDENCE = 0.8
const UNKNOWN = '__unknown__'

const ROLE_GROUP_ORDER: { role: IngredientRole; label: string }[] = [
  { role: 'active', label: 'Active ingredients' },
  { role: 'inactive', label: 'Inactive ingredients' },
  { role: 'nutrient', label: 'Nutrients' },
  { role: 'food_additive', label: 'Food additives' },
  { role: 'warning', label: 'Warnings & precautions' },
  { role: 'other', label: 'Other content' },
]

const MATCH_TYPE_LABELS: Record<IngredientMatchType, string> = {
  exact_common: 'Common name',
  exact_scientific: 'Scientific name',
  exact_chemical: 'Chemical name',
  exact_synonym: 'Synonym',
  exact_abbreviation: 'Abbreviation',
  exact_identifier: 'Identifier',
  fuzzy_candidate: 'Similar name (confirm)',
  ambiguous_alias: 'Ambiguous term',
  user_confirmed: 'Confirmed by you',
  none: 'Unmatched',
}

const categoryItems = CATEGORIES.map((c) => ({ value: c, label: CATEGORY_META[c].label }))

export function ReviewView({ scanId }: { scanId: string }) {
  const router = useRouter()
  const { data: scan, isLoading, error } = useScan(scanId)
  const [category, setCategory] = useState<Category | null>(null)
  const [choices, setChoices] = useState<Record<string, string>>({})
  const [submitting, setSubmitting] = useState(false)

  if (isLoading) {
    return (
      <div className="flex flex-col gap-6">
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-64 w-full" />
      </div>
    )
  }
  if (error || !scan) {
    return <p className="text-sm text-destructive">This scan could not be loaded.</p>
  }

  const activeCategory = category ?? scan.category
  const needsDecision = scan.ingredients.filter((i) => i.status !== 'resolved' && i.role !== 'warning')
  const undecided = needsDecision.filter((i) => !choices[i.itemId])

  async function handleCategoryChange(next: Category) {
    setCategory(next)
    try {
      await updateScanCategory(scanId, next)
      await mutate(['scan', scanId])
      setChoices({})
      toast.success(`Re-identified items using ${CATEGORY_META[next].short} rules.`)
    } catch {
      toast.error('Could not update the category.')
    }
  }

  async function handleAnalyse() {
    setSubmitting(true)
    try {
      await confirmScanIngredients(
        scanId,
        needsDecision.map((i) => {
          const picked = choices[i.itemId]
          return !picked || picked === UNKNOWN
            ? { itemId: i.itemId, status: 'unknown' as const }
            : { itemId: i.itemId, canonicalId: picked }
        }),
      )
      await startAnalysis(scanId, 'full')
      await Promise.all([
        mutate(['scan', scanId]),
        mutate(['report', scanId]),
        mutate((key) => Array.isArray(key) && (key[0] === 'scans' || key[0] === 'scans-page' || key[0] === 'stats')),
      ])
      router.push(`/scans/${scanId}/report`)
    } catch {
      setSubmitting(false)
      toast.error('Analysis could not be started. Try again.')
    }
  }

  return (
    <>
      <PageHeader
        eyebrow={
          <Link href="/history" className="inline-flex items-center gap-1 hover:text-foreground">
            <ArrowLeft className="size-3.5" aria-hidden="true" /> History
          </Link>
        }
        title={`Review: ${scan.title}`}
        description="Check what the scanner read before any analysis runs. Low-confidence words are underlined; ingredients that could not be matched need your decision."
      />

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
          <div className="flex min-w-0 flex-col gap-6">
          <Card>
            <CardHeader>
              <CardTitle>Recognised label text</CardTitle>
              <CardDescription>
                {scan.images.length} images · {scan.regions.length} regions. Edit any region if the reading is wrong.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-5">
              {scan.images.some((img) => img.qualityFlags.length > 0) ? (
                <div className="flex flex-col gap-2 rounded-lg border border-warning/40 bg-warning/10 p-3">
                  <p className="text-xs font-medium text-warning-foreground">Image quality & processing notes</p>
                  <ul className="flex flex-col gap-1 text-xs text-muted-foreground">
                    {scan.images
                      .filter((img) => img.qualityFlags.length > 0)
                      .map((img) => (
                        <li key={img.id}>
                          Photo {img.pageNo}: {img.qualityFlags.map((f) => f.replaceAll('_', ' ')).join(', ')}
                        </li>
                      ))}
                  </ul>
                </div>
              ) : null}

              {scan.images.length > 0 ? (
                <ul className="grid grid-cols-3 gap-2 sm:grid-cols-6">
                  {scan.images.map((img) => (
                    <li key={img.id} className="overflow-hidden rounded-lg border border-border bg-muted">
                      {/* eslint-disable-next-line @next/next/no-img-element -- authenticated private preview endpoint */}
                      <img
                        src={getScanImagePreviewUrl(scanId, img.id)}
                        crossOrigin="use-credentials"
                        alt={`Uploaded label photo ${img.pageNo}`}
                        className="aspect-[3/4] size-full object-cover"
                      />
                    </li>
                  ))}
                </ul>
              ) : null}

              {scan.regions.length > 0 ? (
                scan.regions.map((region) => (
                  <RegionBlock key={region.id} scanId={scanId} region={region} />
                ))
              ) : (
                <ManualFallbackBlock scanId={scanId} />
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Ingredients & extracted items</CardTitle>
              <CardDescription>
                {scan.ingredients.length - needsDecision.length} matched automatically · {needsDecision.length} need
                your decision · separated using {CATEGORY_META[activeCategory].short} rules
              </CardDescription>
            </CardHeader>
            <CardContent className="px-0">
              {scan.ingredients.some((i) => i.role) ? (
                <div className="flex flex-col gap-5">
                  {ROLE_GROUP_ORDER.map(({ role, label }) => {
                    const groupItems = scan.ingredients.filter((i) => (i.role ?? 'other') === role)
                    if (groupItems.length === 0) return null
                    return (
                      <section key={role} aria-label={label} className="flex flex-col gap-2">
                        <h3 className="flex items-center justify-between px-6 text-xs font-semibold tracking-wide text-muted-foreground uppercase">
                          <span>{label}</span>
                          <span className="font-mono tabular-nums">{groupItems.length}</span>
                        </h3>
                        <ol className="flex flex-col divide-y divide-border border-y border-border">
                          {groupItems.map((ingredient) => (
                            <IngredientRow
                              key={ingredient.itemId}
                              category={activeCategory}
                              ingredient={ingredient}
                              choice={choices[ingredient.itemId]}
                              onChoose={(value) => setChoices((prev) => ({ ...prev, [ingredient.itemId]: value }))}
                            />
                          ))}
                        </ol>
                      </section>
                    )
                  })}
                </div>
              ) : (
                <ol className="flex flex-col divide-y divide-border border-y border-border">
                  {scan.ingredients.map((ingredient) => (
                    <IngredientRow
                      key={ingredient.itemId}
                      category={activeCategory}
                      ingredient={ingredient}
                      choice={choices[ingredient.itemId]}
                      onChoose={(value) => setChoices((prev) => ({ ...prev, [ingredient.itemId]: value }))}
                    />
                  ))}
                </ol>
              )}
            </CardContent>
          </Card>
        </div>

        <div className="flex min-w-0 flex-col gap-6 lg:sticky lg:top-8 lg:h-fit">
          <Card>
            <CardHeader>
              <CardTitle>Category</CardTitle>
              <CardDescription>
                {scan.categorySource === 'auto' && !category ? 'Detected from the label.' : 'Set by you.'}
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-2">
              <Label htmlFor="review-category" className="sr-only">
                Product category
              </Label>
              <Select
                items={categoryItems}
                value={activeCategory}
                onValueChange={(v) => v && handleCategoryChange(v as Category)}
              >
                <SelectTrigger id="review-category" className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {categoryItems.map((item) => (
                    <SelectItem key={item.value} value={item.value}>
                      {item.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <p className="text-xs leading-relaxed text-muted-foreground">{CATEGORY_META[activeCategory].exposure}</p>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="flex flex-col gap-4">
              <div className="flex items-start gap-3">
                {undecided.length === 0 ? (
                  <CircleCheck className="mt-0.5 size-5 shrink-0 text-primary" aria-hidden="true" />
                ) : (
                  <TriangleAlert className="mt-0.5 size-5 shrink-0 text-warning-foreground" aria-hidden="true" />
                )}
                <p className="text-sm leading-relaxed">
                  {undecided.length === 0
                    ? 'All ingredients have a decision. Ready to analyse.'
                    : `${undecided.length} ingredient${undecided.length === 1 ? '' : 's'} still need a decision. Unresolved items are reported as data gaps.`}
                </p>
              </div>
              <Button size="lg" className="h-10" onClick={handleAnalyse} disabled={submitting}>
                {submitting ? <Loader2 className="animate-spin" data-icon="inline-start" /> : null}
                {submitting ? 'Starting analysis…' : 'Confirm & analyse'}
              </Button>
              <p className="text-xs leading-relaxed text-muted-foreground">
                Analysis retrieves evidence for each confirmed ingredient and writes a cited report.
              </p>
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  )
}

function ManualFallbackBlock({ scanId }: { scanId: string }) {
  const [text, setText] = useState('')
  const [saving, setSaving] = useState(false)

  async function saveManual() {
    if (text.trim().length < 3) return
    setSaving(true)
    try {
      await submitManualText(scanId, text.trim(), 'ingredients')
      await mutate(['scan', scanId])
      setText('')
      toast.success('Label text saved and ingredients parsed.')
    } catch {
      toast.error('Could not save the label text.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="flex flex-col gap-3 rounded-lg border border-dashed border-border p-4">
      <div className="flex items-start gap-2">
        <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warning-foreground" aria-hidden="true" />
        <p className="text-sm leading-relaxed text-muted-foreground">
          No readable text was extracted from the uploaded photos. ScanExp never invents missing text — retake clearer
          photos or paste the ingredient list below.
        </p>
      </div>
      <Label htmlFor="manual-fallback-text" className="sr-only">
        Enter ingredient text manually
      </Label>
      <Textarea
        id="manual-fallback-text"
        value={text}
        onChange={(e) => setText(e.target.value)}
        rows={4}
        placeholder="Ingredients: Water, Glycerin, ..."
        className="font-mono text-sm"
      />
      <Button size="sm" className="self-start" onClick={saveManual} disabled={saving || text.trim().length < 3}>
        {saving ? <Loader2 className="animate-spin" data-icon="inline-start" /> : null}
        Add label text
      </Button>
    </div>
  )
}

function RegionBlock({ scanId, region }: { scanId: string; region: TextRegion }) {
  const [editing, setEditing] = useState(false)
  const [text, setText] = useState(region.text)
  const [saved, setSaved] = useState(region.text)
  const lowCount = region.words.filter((w) => w.confidence < LOW_CONFIDENCE).length

  async function save() {
    try {
      await updateRegionText(scanId, region.id, text)
      await mutate(['scan', scanId])
    } catch {
      toast.error('Could not save the correction.')
      return
    }
    setSaved(text)
    setEditing(false)
    toast.success('Correction saved. Ingredients will be re-parsed.')
  }

  return (
    <section className="flex flex-col gap-2" aria-labelledby={`${region.id}-title`}>
      <div className="flex items-center justify-between gap-3">
        <h3 id={`${region.id}-title`} className="flex items-center gap-2 text-sm font-medium">
          {REGION_LABELS[region.regionType]}
          <span className="font-mono text-xs font-normal text-muted-foreground">
            conf {region.meanConfidence.toFixed(2)}
            {lowCount > 0 ? ` · ${lowCount} uncertain` : ''}
          </span>
        </h3>
        {!editing ? (
          <Button variant="ghost" size="sm" onClick={() => setEditing(true)}>
            <Pencil data-icon="inline-start" /> Edit
          </Button>
        ) : null}
      </div>
      {editing ? (
        <div className="flex flex-col gap-2">
          <Label htmlFor={`${region.id}-edit`} className="sr-only">
            Edit {REGION_LABELS[region.regionType]} text
          </Label>
          <Textarea
            id={`${region.id}-edit`}
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={4}
            className="font-mono text-sm"
          />
          <div className="flex gap-2">
            <Button size="sm" onClick={save}>
              Save correction
            </Button>
            <Button
              size="sm"
              variant="ghost"
              onClick={() => {
                setText(saved)
                setEditing(false)
              }}
            >
              Cancel
            </Button>
          </div>
        </div>
      ) : saved !== region.text ? (
        <p className="rounded-lg border border-border bg-muted p-3 font-mono text-sm leading-7 break-words">{saved}</p>
      ) : (
        <p className="rounded-lg border border-border bg-muted p-3 font-mono text-sm leading-7 break-words">
          {region.words.map((word, i) => {
            const low = word.confidence < LOW_CONFIDENCE
            return (
              <span key={i}>
                {low ? (
                  <span
                    className="underline decoration-destructive decoration-wavy underline-offset-4"
                    title={word.suggestion ? `Low confidence. Did you mean "${word.suggestion}"?` : 'Low confidence'}
                  >
                    {word.text}
                    <span className="sr-only">
                      {' '}
                      (low confidence{word.suggestion ? `, suggested: ${word.suggestion}` : ''})
                    </span>
                  </span>
                ) : (
                  word.text
                )}{' '}
              </span>
            )
          })}
        </p>
      )}
    </section>
  )
}

function IngredientRow({
  category,
  ingredient,
  choice,
  onChoose,
}: {
  category: Category
  ingredient: ParsedIngredient
  choice?: string
  onChoose: (value: string) => void
}) {
  const [searchOpen, setSearchOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<{ canonicalId: string; name: string; synonyms: string[] }[]>([])
  const [searching, setSearching] = useState(false)
  const needsDecision = ingredient.status !== 'resolved' && ingredient.role !== 'warning'
  const idEntries = Object.entries(ingredient.identifiers ?? {}).filter(([, v]) => Boolean(v))

  async function runSearch() {
    const q = query.trim()
    if (!q) return
    setSearching(true)
    try {
      const res = await searchIngredients(q, category)
      setResults(res.items)
    } catch {
      toast.error('Could not search ingredients.')
    } finally {
      setSearching(false)
    }
  }

  return (
    <li className={cn('flex flex-col gap-3 px-6 py-3', needsDecision && !choice && 'bg-warning/10')}>
      <div className="flex items-start gap-3">
        <span className="mt-0.5 w-5 shrink-0 font-mono text-xs text-muted-foreground tabular-nums">
          {ingredient.position}
        </span>
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <div className="flex flex-wrap items-center gap-2">
            <span className="truncate text-sm font-medium">
              {ingredient.canonicalName ?? ingredient.rawText}
            </span>
            {ingredient.statedAmount ? (
              <span className="rounded bg-muted px-1.5 py-0.5 font-mono text-[11px] text-primary">
                {ingredient.statedAmount}
              </span>
            ) : null}
            {ingredient.matchType && ingredient.matchType !== 'none' ? (
              <span className="rounded border border-border px-1.5 py-0.5 text-[11px] text-muted-foreground">
                {MATCH_TYPE_LABELS[ingredient.matchType]}
              </span>
            ) : null}
          </div>
          <span className="truncate font-mono text-xs text-muted-foreground">
            read as &ldquo;{ingredient.rawText}&rdquo; · {Math.round(ingredient.confidence * 100)}% match
          </span>
          {idEntries.length > 0 ? (
            <span className="flex flex-wrap gap-x-2 gap-y-0.5 font-mono text-[11px] text-muted-foreground">
              {idEntries.map(([k, v]) => (
                <span key={k}>
                  {k === 'eNumber' ? 'E' : k.toUpperCase()}: {v}
                </span>
              ))}
            </span>
          ) : null}
        </div>
        {ingredient.status === 'resolved' ? (
          <CircleCheck className="mt-0.5 size-4 shrink-0 text-primary" aria-label="Matched" />
        ) : (
          <CircleHelp className="mt-0.5 size-4 shrink-0 text-warning-foreground" aria-label="Needs decision" />
        )}
      </div>
      {needsDecision ? (
        <fieldset className="flex flex-col gap-2 pl-8">
          <legend className="mb-1 text-xs text-muted-foreground">
            {ingredient.ambiguityReason ??
              (ingredient.status === 'uncertain'
                ? 'Which ingredient is this?'
                : 'No confident match. Pick one, search, or mark unknown:')}
          </legend>
          <div className="flex flex-wrap gap-2">
            {ingredient.candidates.map((candidate) => (
              <ChoiceChip
                key={candidate.canonicalId}
                selected={choice === candidate.canonicalId}
                onClick={() => onChoose(candidate.canonicalId)}
              >
                {candidate.name}
                <span className="font-mono text-[11px] opacity-70">{Math.round(candidate.score * 100)}%</span>
              </ChoiceChip>
            ))}
            {results
              .filter((r) => !ingredient.candidates.some((c) => c.canonicalId === r.canonicalId))
              .map((r) => (
                <ChoiceChip
                  key={r.canonicalId}
                  selected={choice === r.canonicalId}
                  onClick={() => onChoose(r.canonicalId)}
                >
                  {r.name}
                </ChoiceChip>
              ))}
            <ChoiceChip selected={choice === UNKNOWN} onClick={() => onChoose(UNKNOWN)}>
              Mark as unknown
            </ChoiceChip>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="h-8 rounded-full px-2.5 text-xs"
              onClick={() => setSearchOpen((v) => !v)}
            >
              <Search className="size-3.5" data-icon="inline-start" aria-hidden="true" />
              Search
            </Button>
          </div>
          {searchOpen ? (
            <div className="mt-1 flex max-w-sm items-center gap-2">
              <Input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    e.preventDefault()
                    void runSearch()
                  }
                }}
                placeholder="Search common, chemical, CAS or E-number"
                className="h-8 text-xs"
              />
              <Button type="button" size="sm" variant="outline" className="h-8" onClick={runSearch} disabled={searching}>
                {searching ? <Loader2 className="size-3.5 animate-spin" /> : 'Find'}
              </Button>
            </div>
          ) : null}
        </fieldset>
      ) : null}
    </li>
  )
}

function ChoiceChip({
  selected,
  onClick,
  children,
}: {
  selected: boolean
  onClick: () => void
  children: React.ReactNode
}) {
  return (
    <button
      type="button"
      aria-pressed={selected}
      onClick={onClick}
      className={cn(
        'inline-flex h-8 items-center gap-2 rounded-full border px-3 text-sm transition-colors',
        selected
          ? 'border-primary bg-primary text-primary-foreground'
          : 'border-border bg-background text-foreground hover:border-primary/50',
      )}
    >
      {children}
    </button>
  )
}

export { buttonVariants }
