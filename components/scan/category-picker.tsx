'use client'

import { Check, Sparkles } from 'lucide-react'
import type { Category } from '@/lib/api/types'
import { CATEGORIES, CATEGORY_META } from '@/lib/constants'
import { CATEGORY_ICONS } from '@/components/shared/category-icon'

export type CategoryChoice = Category | 'auto'

const OPTIONS: { value: CategoryChoice; label: string; hint: string }[] = [
  { value: 'auto', label: 'Auto-detect', hint: 'Read from the label' },
  ...CATEGORIES.map((c) => ({ value: c, label: CATEGORY_META[c].short, hint: CATEGORY_META[c].label })),
]

export function CategoryPicker({
  value,
  disabled,
  onChange,
}: {
  value: CategoryChoice
  disabled: boolean
  onChange: (value: CategoryChoice) => void
}) {
  return (
    <fieldset disabled={disabled} className="flex flex-col gap-3">
      <legend className="mb-3 text-sm font-medium">Product category</legend>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
        {OPTIONS.map((option) => {
          const Icon = option.value === 'auto' ? Sparkles : CATEGORY_ICONS[option.value]
          return (
            <label
              key={option.value}
              className="group relative flex min-h-16 cursor-pointer items-center gap-3 rounded-xl border border-border p-3 transition-all duration-200 ease-out hover:-translate-y-0.5 hover:border-primary/40 hover:bg-muted/70 hover:shadow-xs has-checked:border-primary has-checked:bg-accent/90 has-checked:shadow-xs has-checked:ring-1 has-checked:ring-primary/30 has-focus-visible:ring-3 has-focus-visible:ring-ring/50 has-disabled:cursor-not-allowed has-disabled:opacity-60"
            >
              <input
                type="radio"
                name="category"
                value={option.value}
                checked={value === option.value}
                onChange={() => onChange(option.value)}
                className="sr-only"
              />
              <span
                aria-hidden="true"
                className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-border bg-muted text-foreground transition-all duration-200 group-hover:scale-105 group-has-checked:scale-105 group-has-checked:border-primary group-has-checked:bg-primary group-has-checked:text-primary-foreground"
              >
                <Icon className="size-4" />
              </span>
              <span className="flex min-w-0 flex-col gap-0.5 pr-4">
                <span className="text-sm font-medium leading-tight">{option.label}</span>
                <span className="text-xs leading-snug text-pretty text-muted-foreground">{option.hint}</span>
              </span>
              <Check
                aria-hidden="true"
                className="animate-in zoom-in-75 duration-150 absolute top-2 right-2 hidden size-3.5 text-primary group-has-checked:block"
              />
            </label>
          )
        })}
      </div>
      <p className="text-xs leading-relaxed text-pretty text-muted-foreground">
        {value === 'auto'
          ? 'ScanExp picks the category from the label. You can change it on the review screen.'
          : CATEGORY_META[value].disclaimer}
      </p>
    </fieldset>
  )
}
