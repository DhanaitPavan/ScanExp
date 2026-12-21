'use client'

import Link from 'next/link'
import { useState } from 'react'
import { ScanLine, Search } from 'lucide-react'
import type { Category, ScanSummary } from '@/lib/api/types'
import { listMyScans } from '@/lib/api/services'
import { CATEGORIES, CATEGORY_META } from '@/lib/constants'
import { useScansPage } from '@/lib/data/hooks'
import { cn } from '@/lib/utils'
import { PageHeader } from '@/components/shared/page-header'
import { ScanRow } from '@/components/scans/scan-row'
import { Button, buttonVariants } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'

export function HistoryView() {
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState<Category | 'all'>('all')
  const [extraItems, setExtraItems] = useState<ScanSummary[]>([])
  const [extraCursor, setExtraCursor] = useState<string | null>(null)
  const [loadingMore, setLoadingMore] = useState(false)

  const activeCategory = category === 'all' ? undefined : category
  const { data: page, isLoading, error } = useScansPage({
    limit: 20,
    q: query,
    category: activeCategory,
  })

  const filtered = [...(page?.items ?? []), ...extraItems]
  const nextCursor = extraCursor !== null ? extraCursor : (page?.nextCursor ?? null)

  function handleQueryChange(next: string) {
    setQuery(next)
    setExtraItems([])
    setExtraCursor(null)
  }

  function handleCategoryChange(next: Category | 'all') {
    setCategory(next)
    setExtraItems([])
    setExtraCursor(null)
  }

  async function loadMore() {
    if (!nextCursor || loadingMore) return
    setLoadingMore(true)
    try {
      const more = await listMyScans({
        limit: 20,
        cursor: nextCursor,
        q: query.trim() || undefined,
        category: activeCategory,
      })
      setExtraItems((prev) => [...prev, ...more.items])
      setExtraCursor(more.nextCursor ?? '')
    } finally {
      setLoadingMore(false)
    }
  }

  return (
    <>
      <PageHeader
        title="History"
        description="Every scan you have made. Images are removed automatically after your retention period."
        actions={
          <Link href="/scan" className={buttonVariants()}>
            <ScanLine data-icon="inline-start" /> New scan
          </Link>
        }
      />

      <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div className="relative w-full md:max-w-xs">
          <Label htmlFor="history-search" className="sr-only">
            Search scans
          </Label>
          <Search
            className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
            aria-hidden="true"
          />
          <Input
            id="history-search"
            value={query}
            onChange={(e) => handleQueryChange(e.target.value)}
            placeholder="Search by product"
            className="pl-9"
          />
        </div>
        <div role="group" aria-label="Filter by category" className="flex flex-wrap gap-2">
          {(['all', ...CATEGORIES] as const).map((c) => (
            <button
              key={c}
              type="button"
              aria-pressed={category === c}
              onClick={() => handleCategoryChange(c)}
              className={cn(
                'h-8 rounded-full border px-3 text-sm transition-colors',
                category === c
                  ? 'border-primary bg-primary text-primary-foreground'
                  : 'border-border text-foreground hover:border-primary/50',
              )}
            >
              {c === 'all' ? 'All' : CATEGORY_META[c].short}
            </button>
          ))}
        </div>
      </div>

      <div className="rounded-xl border border-border bg-card p-2">
        {isLoading ? (
          <div className="flex flex-col gap-2 p-2">
            {Array.from({ length: 6 }).map((_, i) => (
              <Skeleton key={i} className="h-14 w-full" />
            ))}
          </div>
        ) : error ? (
          <p className="px-4 py-12 text-center text-sm text-destructive">Could not load scan history.</p>
        ) : filtered.length === 0 ? (
          <p className="px-4 py-12 text-center text-sm text-muted-foreground">No scans match these filters.</p>
        ) : (
          <div className="flex flex-col gap-2">
            <ul className="flex flex-col">
              {filtered.map((scan) => (
                <ScanRow key={scan.id} scan={scan} />
              ))}
            </ul>
            {nextCursor ? (
              <div className="flex justify-center pt-2 pb-1">
                <Button variant="outline" size="sm" onClick={loadMore} disabled={loadingMore}>
                  {loadingMore ? 'Loading…' : 'Load more'}
                </Button>
              </div>
            ) : null}
          </div>
        )}
      </div>
    </>
  )
}
