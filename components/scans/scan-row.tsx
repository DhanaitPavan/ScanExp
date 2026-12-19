import Link from 'next/link'
import { ChevronRight } from 'lucide-react'
import type { ScanSummary } from '@/lib/api/types'
import { CATEGORY_META } from '@/lib/constants'
import { ConcernBadge } from '@/components/shared/badges'
import { CategoryIcon } from '@/components/shared/category-icon'

const dateFormatter = new Intl.DateTimeFormat('en', { month: 'short', day: 'numeric', year: 'numeric' })

export function scanHref(scan: ScanSummary) {
  return scan.status === 'needs_input' ? `/scans/${scan.id}/review` : `/scans/${scan.id}/report`
}

export function ScanStatusCell({ scan }: { scan: ScanSummary }) {
  if (scan.status === 'complete' && scan.overallConcern) return <ConcernBadge level={scan.overallConcern} size="sm" />
  if (scan.status === 'needs_input')
    return (
      <span className="inline-flex h-6 items-center rounded-full border border-warning/50 bg-warning/15 px-2 text-xs font-medium text-warning-foreground">
        Needs your review
      </span>
    )
  if (scan.status === 'failed')
    return (
      <span className="inline-flex h-6 items-center rounded-full border border-destructive/30 bg-destructive/10 px-2 text-xs font-medium text-destructive">
        Could not read label
      </span>
    )
  return (
    <span className="inline-flex h-6 items-center rounded-full border border-border bg-muted px-2 text-xs font-medium text-muted-foreground">
      Processing
    </span>
  )
}

export function ScanRow({ scan }: { scan: ScanSummary }) {
  return (
    <li>
      <Link
        href={scanHref(scan)}
        className="group flex items-center gap-4 rounded-lg px-3 py-3 transition-colors hover:bg-muted focus-visible:bg-muted"
      >
        <CategoryIcon category={scan.category} />
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <span className="truncate text-sm font-medium text-foreground">{scan.title}</span>
          <span className="text-xs leading-relaxed text-pretty text-muted-foreground sm:truncate">
            {CATEGORY_META[scan.category].short} · {scan.ingredientCount} ingredients ·{' '}
            {dateFormatter.format(new Date(scan.createdAt))}
          </span>
        </div>
        <div className="hidden sm:block">
          <ScanStatusCell scan={scan} />
        </div>
        <ChevronRight
          className="size-4 text-muted-foreground transition-transform group-hover:translate-x-0.5"
          aria-hidden="true"
        />
      </Link>
    </li>
  )
}

export { dateFormatter }
