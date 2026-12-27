'use client'

import Link from 'next/link'
import { Camera, ScanLine } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, XAxis } from 'recharts'
import { useScans, useStats } from '@/lib/data/hooks'
import { CONCERN_META } from '@/lib/constants'
import type { ConcernLevel } from '@/lib/api/types'
import { PageHeader } from '@/components/shared/page-header'
import { ScanRow } from '@/components/scans/scan-row'
import { buttonVariants } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from '@/components/ui/chart'
import { Skeleton } from '@/components/ui/skeleton'
import { cn } from '@/lib/utils'

const chartConfig = { scans: { label: 'Scans', color: 'var(--chart-1)' } } satisfies ChartConfig

const CONCERN_ORDER: ConcernLevel[] = ['restricted', 'elevated', 'caution', 'none_found', 'insufficient']
const CONCERN_BAR: Record<ConcernLevel, string> = {
  restricted: 'bg-destructive',
  elevated: 'bg-destructive/60',
  caution: 'bg-warning',
  none_found: 'bg-primary',
  insufficient: 'bg-muted-foreground/40',
}

export function DashboardView() {
  const { data: scans, isLoading } = useScans()
  const { data: stats } = useStats()
  const recent = scans?.slice(0, 5) ?? []
  const needsReview = scans?.filter((s) => s.status === 'needs_input') ?? []
  const completed = scans?.filter((s) => s.status === 'complete' && s.overallConcern) ?? []
  const concernCounts = CONCERN_ORDER.map((level) => ({
    level,
    count: stats ? (stats.concernCounts[level] ?? 0) : completed.filter((s) => s.overallConcern === level).length,
  }))
  const totalCompleted = concernCounts.reduce((sum, item) => sum + item.count, 0)
  const weeklyActivity = stats?.weeklyActivity ?? []

  return (
    <>
      <PageHeader
        title="Dashboard"
        description="Your recent ingredient chats and label scans."
        actions={
          <Link href="/scan" className={buttonVariants()}>
            <ScanLine data-icon="inline-start" /> New scan
          </Link>
        }
      />

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-row items-start justify-between gap-4">
            <div className="flex flex-col gap-1">
              <CardTitle>Recent scans</CardTitle>
              <CardDescription>Open a report or pick up where you left off.</CardDescription>
            </div>
            <Link href="/history" className={buttonVariants({ variant: 'ghost', size: 'sm' })}>
              View all
            </Link>
          </CardHeader>
          <CardContent className="px-3">
            {isLoading ? (
              <div className="flex flex-col gap-2 px-3">
                {Array.from({ length: 4 }).map((_, i) => (
                  <Skeleton key={i} className="h-14 w-full" />
                ))}
              </div>
            ) : recent.length === 0 ? (
              <EmptyState />
            ) : (
              <ul className="flex flex-col">
                {recent.map((scan) => (
                  <ScanRow key={scan.id} scan={scan} />
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <div className="flex flex-col gap-6">
          <Card>
            <CardHeader>
              <CardTitle>Findings across scans</CardTitle>
              <CardDescription>Scans with an evidence report. Chat-only scans are not rated.</CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              <div className="flex h-2.5 overflow-hidden rounded-full bg-muted" aria-hidden="true">
                {concernCounts.map(({ level, count }) =>
                  count > 0 ? (
                    <span
                      key={level}
                      className={CONCERN_BAR[level]}
                      style={{ width: `${(count / Math.max(totalCompleted, 1)) * 100}%` }}
                    />
                  ) : null,
                )}
              </div>
              <ul className="flex flex-col gap-2 text-sm">
                {concernCounts.map(({ level, count }) => (
                  <li key={level} className="flex items-center justify-between gap-3">
                    <span className="flex items-center gap-2 text-foreground">
                      <span className={cn('size-2.5 rounded-full', CONCERN_BAR[level])} aria-hidden="true" />
                      {CONCERN_META[level].label}
                    </span>
                    <span className="font-mono text-muted-foreground tabular-nums">{count}</span>
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Scans per week</CardTitle>
              <CardDescription>Last 8 weeks</CardDescription>
            </CardHeader>
            <CardContent>
              {weeklyActivity.length > 0 ? (
                <ChartContainer config={chartConfig} className="aspect-auto h-36 w-full">
                  <BarChart data={weeklyActivity} margin={{ left: 0, right: 0, top: 4, bottom: 0 }}>
                    <CartesianGrid vertical={false} />
                    <XAxis dataKey="week" tickLine={false} axisLine={false} tickMargin={8} fontSize={11} interval={1} />
                    <ChartTooltip cursor={false} content={<ChartTooltipContent hideLabel />} />
                    <Bar dataKey="scans" fill="var(--color-scans)" radius={4} />
                  </BarChart>
                </ChartContainer>
              ) : (
                <p className="py-10 text-center text-xs text-muted-foreground">No activity recorded yet.</p>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  )
}

function EmptyState() {
  return (
    <div className="flex flex-col items-center gap-3 px-6 py-12 text-center">
      <span className="flex size-10 items-center justify-center rounded-full bg-accent text-accent-foreground">
        <Camera className="size-5" aria-hidden="true" />
      </span>
      <p className="font-medium">No scans yet</p>
      <p className="max-w-xs text-sm text-muted-foreground">
        Photograph the ingredient panel of any product to get your first cited report.
      </p>
      <Link href="/scan" className={buttonVariants()}>
        Start a scan
      </Link>
    </div>
  )
}
