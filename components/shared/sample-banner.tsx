'use client'

import { FlaskConical } from 'lucide-react'
import { isSampleMode } from '@/lib/data/hooks'

export function SampleBanner() {
  if (!isSampleMode) return null
  return (
    <div
      role="note"
      className="flex items-start gap-2 border-b border-warning/40 bg-warning/15 px-4 py-2 text-sm leading-relaxed text-warning-foreground md:px-8"
    >
      <FlaskConical className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
      <p className="text-pretty">
        <span className="font-semibold">Sample data.</span> Ingredients, findings and references shown here are
        fictional and exist only to preview the interface. Connect the backend with{' '}
        <code className="rounded bg-background/70 px-1 font-mono text-xs">NEXT_PUBLIC_API_BASE_URL</code> to see real
        results.
      </p>
    </div>
  )
}
