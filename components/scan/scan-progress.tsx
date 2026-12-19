'use client'

import { Check, Loader2 } from 'lucide-react'
import type { StreamStage } from '@/lib/api/types'
import { cn } from '@/lib/utils'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'

export function ScanProgress({
  stages,
  activeIndex,
  uploadPercent,
  uploadedCount,
  totalImages,
}: {
  stages: { id: StreamStage; label: string }[]
  activeIndex: number
  uploadPercent: number
  uploadedCount: number
  totalImages: number
}) {
  return (
    <Card className="h-fit lg:sticky lg:top-10">
      <CardHeader>
        <CardTitle>Progress</CardTitle>
        <CardDescription>Each stage streams as it completes.</CardDescription>
      </CardHeader>
      <CardContent>
        <ol className="flex flex-col gap-3" aria-live="polite">
          {stages.map((s, index) => {
            const done = activeIndex > index
            const current = activeIndex === index
            return (
              <li key={s.id} className="flex flex-col gap-2">
                <div className="flex items-center gap-3 text-sm">
                  <span
                    className={cn(
                      'flex size-6 shrink-0 items-center justify-center rounded-full border',
                      done && 'border-primary bg-primary text-primary-foreground',
                      current && 'border-primary text-primary',
                      !done && !current && 'border-border text-muted-foreground',
                    )}
                  >
                    {done ? (
                      <Check className="size-3.5" aria-hidden="true" />
                    ) : current ? (
                      <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
                    ) : (
                      <span className="font-mono text-[10px]">{index + 1}</span>
                    )}
                  </span>
                  <span className={cn('flex-1', current || done ? 'text-foreground' : 'text-muted-foreground')}>
                    {s.label}
                    {current ? <span className="sr-only"> (in progress)</span> : null}
                    {done ? <span className="sr-only"> (done)</span> : null}
                  </span>
                  {s.id === 'uploading' && current ? (
                    <span className="font-mono text-xs text-muted-foreground tabular-nums">{uploadPercent}%</span>
                  ) : null}
                </div>
                {s.id === 'uploading' && current ? (
                  <div className="flex flex-col gap-1.5 pl-9">
                    <div
                      role="progressbar"
                      aria-label="Upload progress"
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-valuenow={uploadPercent}
                      className="h-1.5 w-full overflow-hidden rounded-full bg-muted"
                    >
                      <div
                        className="h-full rounded-full bg-primary transition-[width] duration-200"
                        style={{ width: `${uploadPercent}%` }}
                      />
                    </div>
                    <span className="text-xs text-muted-foreground tabular-nums">
                      {uploadedCount} of {totalImages} {totalImages === 1 ? 'photo' : 'photos'} uploaded
                    </span>
                  </div>
                ) : null}
              </li>
            )
          })}
        </ol>
        <p className="mt-4 border-t border-border pt-4 text-xs leading-relaxed text-muted-foreground">
          The scan pauses after identifying ingredients so you can correct anything the scanner misread.
        </p>
      </CardContent>
    </Card>
  )
}
