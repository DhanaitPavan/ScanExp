'use client'

import { Loader2, RefreshCw, ScanLine } from 'lucide-react'
import { Button } from '@/components/ui/button'

export type ScanPhase = 'idle' | 'running' | 'upload-failed'

export function ScanActionBar({
  phase,
  summary,
  stageLabel,
  overallPercent,
  failedCount,
  onRetry,
  onStartOver,
}: {
  phase: ScanPhase
  summary: string
  stageLabel: string | null
  overallPercent: number
  failedCount: number
  onRetry: () => void
  onStartOver: () => void
}) {
  return (
    <div className="fixed inset-x-0 bottom-0 z-20 flex flex-col gap-3 border-t border-border bg-background/95 px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] backdrop-blur lg:static lg:z-auto lg:border-0 lg:bg-transparent lg:p-0 lg:backdrop-blur-none">
      {phase === 'running' ? (
        <div className="flex flex-col gap-1.5 lg:hidden" aria-hidden="true">
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium text-foreground">{stageLabel ?? 'Starting…'}</span>
            <span className="font-mono text-muted-foreground tabular-nums">{overallPercent}%</span>
          </div>
          <div className="h-1 w-full overflow-hidden rounded-full bg-muted">
            <div
              className="h-full rounded-full bg-primary transition-[width] duration-300"
              style={{ width: `${overallPercent}%` }}
            />
          </div>
        </div>
      ) : null}

      <div className="flex flex-col gap-2 lg:flex-row lg:items-center lg:gap-3">
        {phase === 'upload-failed' ? (
          <div className="flex gap-2">
            <Button type="button" size="lg" onClick={onRetry} className="h-12 flex-1 px-4 text-base lg:h-10 lg:flex-none lg:text-sm">
              <RefreshCw data-icon="inline-start" aria-hidden="true" />
              Retry {failedCount} {failedCount === 1 ? 'upload' : 'uploads'}
            </Button>
            <Button
              type="button"
              size="lg"
              variant="outline"
              onClick={onStartOver}
              className="h-12 px-4 text-base lg:h-10 lg:text-sm"
            >
              Start over
            </Button>
          </div>
        ) : (
          <Button
            type="submit"
            size="lg"
            disabled={phase === 'running'}
            className="h-12 w-full px-4 text-base lg:h-10 lg:w-auto lg:text-sm"
          >
            {phase === 'running' ? (
              <Loader2 className="animate-spin" data-icon="inline-start" aria-hidden="true" />
            ) : (
              <ScanLine data-icon="inline-start" aria-hidden="true" />
            )}
            {phase === 'running' ? 'Scanning…' : 'Start scan'}
          </Button>
        )}
        <span className="text-center text-xs text-muted-foreground lg:text-left">
          <span className="lg:hidden">{summary}</span>
          <span className="hidden lg:inline">You can review every ingredient before analysis.</span>
        </span>
      </div>
    </div>
  )
}
