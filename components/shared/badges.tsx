import { CircleAlert, CircleCheck, CircleDashed, OctagonAlert, TriangleAlert } from 'lucide-react'
import type { ConcernLevel, EvidenceGrade } from '@/lib/api/types'
import { CONCERN_META, EVIDENCE_GRADE_META } from '@/lib/constants'
import { cn } from '@/lib/utils'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'

const concernStyles: Record<ConcernLevel, string> = {
  restricted: 'border-destructive/30 bg-destructive/10 text-destructive',
  elevated: 'border-destructive/25 bg-destructive/5 text-destructive',
  caution: 'border-warning/50 bg-warning/15 text-warning-foreground',
  none_found: 'border-primary/25 bg-accent text-accent-foreground',
  insufficient: 'border-border bg-muted text-muted-foreground',
}

const concernIcons = {
  restricted: OctagonAlert,
  elevated: CircleAlert,
  caution: TriangleAlert,
  none_found: CircleCheck,
  insufficient: CircleDashed,
}

export function ConcernBadge({
  level,
  size = 'default',
  interactive = true,
  className,
}: {
  level: ConcernLevel
  size?: 'default' | 'sm'
  interactive?: boolean
  className?: string
}) {
  const meta = CONCERN_META[level]
  const Icon = concernIcons[level]
  const classes = cn(
    'inline-flex shrink-0 items-center gap-1.5 rounded-full border font-medium whitespace-nowrap',
    size === 'sm' ? 'h-6 px-2 text-xs' : 'h-7 px-2.5 text-sm',
    concernStyles[level],
    className,
  )
  const content = (
    <>
      <Icon className={size === 'sm' ? 'size-3.5' : 'size-4'} aria-hidden="true" />
      {meta.label}
    </>
  )
  if (!interactive) return <span className={classes}>{content}</span>
  return (
    <Tooltip>
      <TooltipTrigger type="button" className={classes}>
        {content}
      </TooltipTrigger>
      <TooltipContent>{meta.description}</TooltipContent>
    </Tooltip>
  )
}

export function EvidenceBadge({ grade, className }: { grade: EvidenceGrade; className?: string }) {
  const meta = EVIDENCE_GRADE_META[grade]
  return (
    <Tooltip>
      <TooltipTrigger
        type="button"
        className={cn(
          'inline-flex h-6 shrink-0 items-center gap-2 rounded-full border border-border bg-background px-2 text-xs font-medium whitespace-nowrap text-foreground',
          className,
        )}
      >
        <span className="flex items-end gap-0.5" aria-hidden="true">
          {[1, 2, 3, 4].map((step) => (
            <span
              key={step}
              className={cn('w-1 rounded-sm', step <= meta.level ? 'bg-primary' : 'bg-border')}
              style={{ height: `${4 + step * 2}px` }}
            />
          ))}
        </span>
        <span>
          <span className="sr-only">Evidence grade: </span>
          {meta.label} evidence
        </span>
      </TooltipTrigger>
      <TooltipContent>{meta.description}</TooltipContent>
    </Tooltip>
  )
}
