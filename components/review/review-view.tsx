'use client'

import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { useState } from 'react'
import { ArrowLeft, CircleCheck, CircleHelp, Loader2, Pencil, TriangleAlert } from 'lucide-react'
import { toast } from 'sonner'
import type { Category, ParsedIngredient, TextRegion } from '@/lib/api/types'
import { CATEGORIES, CATEGORY_META } from '@/lib/constants'
import { isSampleMode, useScan } from '@/lib/data/hooks'
import { confirmScanIngredients, startAnalysis, updateRegionText, updateScanCategory } from '@/lib/api/services'
import { cn } from '@/lib/utils'
import { PageHeader } from '@/components/shared/page-header'
import { Button, buttonVariants } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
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
  const needsDecision = scan.ingredients.filter((i) => i.status !== 'resolved')
  const undecided = needsDecision.filter((i) => !choices[i.itemId])

  async function handleCategoryChange(next: Category) {
    setCategory(next)
    if (!isSampleMode) {
      try {
        await updateScanCategory(scanId, next)
      } catch {
        toast.error('Could not update the category.')
      }
    }
  }

  async function handleAnalyse() {
    setSubmitting(true)
    try {
      if (!isSampleMode) {
        await confirmScanIngredients(
          scanId,
          needsDecision.map((i) =>
            choices[i.itemId] === UNKNOWN
              ? { itemId: i.itemId, status: 'unknown' as const }
              : { itemId: i.itemId, canonicalId: choices[i.itemId] },
          ),
        )
        await startAnalysis(scanId, 'full')
      } else {
        await new Promise((r) => setTimeout(r, 900))
      }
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
              {scan.regions.map((region) => (
                <RegionBlock key={region.id} scanId={scanId} region={region} />
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Ingredients in label order</CardTitle>
              <CardDescription>
                {scan.ingredients.length - needsDecision.length} matched automatically · {needsDecision.length} need
                your decision
              </CardDescription>
            </CardHeader>
            <CardContent className="px-0">
              <ol className="flex flex-col divide-y divide-border border-y border-border">
                {scan.ingredients.map((ingredient) => (
                  <IngredientRow
                    key={ingredient.itemId}
                    ingredient={ingredient}
                    choice={choices[ingredient.itemId]}
                    onChoose={(value) => setChoices((prev) => ({ ...prev, [ingredient.itemId]: value }))}
                  />
                ))}
              </ol>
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

function RegionBlock({ scanId, region }: { scanId: string; region: TextRegion }) {
  const [editing, setEditing] = useState(false)
  const [text, setText] = useState(region.text)
  const [saved, setSaved] = useState(region.text)
  const lowCount = region.words.filter((w) => w.confidence < LOW_CONFIDENCE).length

  async function save() {
    if (!isSampleMode) {
      try {
        await updateRegionText(scanId, region.id, text)
      } catch {
        toast.error('Could not save the correction.')
        return
      }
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
  ingredient,
  choice,
  onChoose,
}: {
  ingredient: ParsedIngredient
  choice?: string
  onChoose: (value: string) => void
}) {
  const needsDecision = ingredient.status !== 'resolved'
  return (
    <li className={cn('flex flex-col gap-3 px-6 py-3', needsDecision && !choice && 'bg-warning/10')}>
      <div className="flex items-center gap-3">
        <span className="w-5 shrink-0 font-mono text-xs text-muted-foreground tabular-nums">{ingredient.position}</span>
        <div className="flex min-w-0 flex-1 flex-col">
          <span className="truncate text-sm font-medium">
            {ingredient.canonicalName ?? ingredient.rawText}
          </span>
          <span className="truncate font-mono text-xs text-muted-foreground">
            read as &ldquo;{ingredient.rawText}&rdquo; · {Math.round(ingredient.confidence * 100)}% match
          </span>
        </div>
        {ingredient.status === 'resolved' ? (
          <CircleCheck className="size-4 shrink-0 text-primary" aria-label="Matched" />
        ) : (
          <CircleHelp className="size-4 shrink-0 text-warning-foreground" aria-label="Needs decision" />
        )}
      </div>
      {needsDecision ? (
        <fieldset className="flex flex-col gap-2 pl-8">
          <legend className="mb-2 text-xs text-muted-foreground">
            {ingredient.status === 'uncertain' ? 'Which ingredient is this?' : 'No confident match. Pick one or mark unknown:'}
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
            <ChoiceChip selected={choice === UNKNOWN} onClick={() => onChoose(UNKNOWN)}>
              Mark as unknown
            </ChoiceChip>
          </div>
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
