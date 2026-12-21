'use client'

import Link from 'next/link'
import { Button, buttonVariants } from '@/components/ui/button'

export default function AppError({
  error,
  reset,
}: {
  error: Error & { digest?: string }
  reset: () => void
}) {
  return (
    <div className="flex flex-col items-start gap-4 rounded-xl border border-destructive/40 bg-destructive/5 p-6">
      <h1 className="text-xl font-semibold">Something went wrong</h1>
      <p className="max-w-xl text-sm leading-relaxed text-muted-foreground">
        {error.message || 'An unexpected error occurred while loading this view.'}
      </p>
      <div className="flex flex-wrap gap-2">
        <Button onClick={reset}>Try again</Button>
        <Link href="/dashboard" className={buttonVariants({ variant: 'outline' })}>
          Back to dashboard
        </Link>
      </div>
    </div>
  )
}
