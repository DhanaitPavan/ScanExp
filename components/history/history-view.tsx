'use client'

import Link from 'next/link'
import { useState } from 'react'
import { ScanLine, Search } from 'lucide-react'
import type { Category } from '@/lib/api/types'
import { CATEGORIES, CATEGORY_META } from '@/lib/constants'
import { useScans } from '@/lib/data/hooks'
import { cn } from '@/lib/utils'
import { PageHeader } from '@/components/shared/page-header'
import { ScanRow } from '@/components/scans/scan-row'
import { buttonVariants } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'

export function HistoryView() {
  const { data: scans, isLoading } = useScans()
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState<Category | 'all'>('all')

  const filtered = (scans ?? []).filter(
    (s) =>
      (category === 'all' || s.category === category) && s.title.toLowerCase().includes(query.trim().toLowerCase()),
  )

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
            onChange={(e) => setQuery(e.target.value)}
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
              onClick={() => setCategory(c)}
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
        ) : filtered.length === 0 ? (
          <p className="px-4 py-12 text-center text-sm text-muted-foreground">No scans match these filters.</p>
        ) : (
          <ul className="flex flex-col">
            {filtered.map((scan) => (
              <ScanRow key={scan.id} scan={scan} />
            ))}
          </ul>
        )}
      </div>
    </>
  )
}
