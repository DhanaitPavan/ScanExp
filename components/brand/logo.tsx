import Link from 'next/link'
import { cn } from '@/lib/utils'

export function LogoMark({ className }: { className?: string }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        'relative inline-flex size-7 items-center justify-center overflow-hidden rounded-md bg-primary text-primary-foreground',
        className,
      )}
    >
      <span className="absolute inset-x-1.5 top-1/2 h-px -translate-y-1/2 bg-primary-foreground/90" />
      <span className="absolute top-1.5 left-1.5 size-1.5 border-t border-l border-primary-foreground" />
      <span className="absolute top-1.5 right-1.5 size-1.5 border-t border-r border-primary-foreground" />
      <span className="absolute bottom-1.5 left-1.5 size-1.5 border-b border-l border-primary-foreground" />
      <span className="absolute right-1.5 bottom-1.5 size-1.5 border-r border-b border-primary-foreground" />
    </span>
  )
}

export function Logo({ href = '/', className }: { href?: string; className?: string }) {
  return (
    <Link href={href} className={cn('inline-flex items-center gap-2 rounded-md', className)}>
      <LogoMark />
      <span className="text-base font-semibold tracking-tight text-foreground">ScanExp</span>
    </Link>
  )
}
