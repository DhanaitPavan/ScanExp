import { Droplet, Dumbbell, Pill, SprayCan, Wheat, type LucideIcon } from 'lucide-react'
import type { Category } from '@/lib/api/types'
import { cn } from '@/lib/utils'

export const CATEGORY_ICONS: Record<Category, LucideIcon> = {
  cosmetics: Droplet,
  food: Wheat,
  medicines: Pill,
  supplements: Dumbbell,
  other: SprayCan,
}

export function CategoryIcon({ category, className }: { category: Category; className?: string }) {
  const Icon = CATEGORY_ICONS[category]
  return (
    <span
      aria-hidden="true"
      className={cn(
        'inline-flex size-9 shrink-0 items-center justify-center rounded-lg border border-border bg-muted text-foreground',
        className,
      )}
    >
      <Icon className="size-4" />
    </span>
  )
}
