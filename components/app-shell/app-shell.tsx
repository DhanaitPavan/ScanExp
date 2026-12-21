'use client'

import Link from 'next/link'
import { usePathname, useRouter } from 'next/navigation'
import { useState } from 'react'
import { History, LayoutDashboard, LogIn, LogOut, Menu, ScanLine, Settings, UserRound } from 'lucide-react'
import { mutate } from 'swr'
import { cn } from '@/lib/utils'
import { revokeSession } from '@/lib/api/services'
import { useAuthMe } from '@/lib/data/hooks'
import { Logo } from '@/components/brand/logo'
import { ThemeToggle } from '@/components/theme/theme-toggle'
import { Button, buttonVariants } from '@/components/ui/button'
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from '@/components/ui/sheet'

const NAV = [
  { href: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { href: '/scan', label: 'New scan', icon: ScanLine },
  { href: '/history', label: 'History', icon: History },
  { href: '/settings', label: 'Settings', icon: Settings },
]

function NavLinks({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname()
  return (
    <nav aria-label="Main" className="flex flex-col gap-1">
      {NAV.map((item) => {
        const active =
          pathname === item.href ||
          (item.href === '/history' && pathname.startsWith('/scans/')) ||
          (item.href === '/history' && pathname.startsWith('/ingredients/'))
        return (
          <Link
            key={item.href}
            href={item.href}
            onClick={onNavigate}
            aria-current={active ? 'page' : undefined}
            className={cn(
              'flex h-9 items-center gap-2.5 rounded-lg px-2.5 text-sm font-medium transition-colors',
              active
                ? 'bg-sidebar-accent text-sidebar-accent-foreground'
                : 'text-sidebar-foreground/75 hover:bg-sidebar-accent/60 hover:text-sidebar-foreground',
            )}
          >
            <item.icon className="size-4" aria-hidden="true" />
            {item.label}
          </Link>
        )
      })}
    </nav>
  )
}

function AccountCard({ onNavigate }: { onNavigate?: () => void }) {
  const router = useRouter()
  const { data: me } = useAuthMe()
  const [signingOut, setSigningOut] = useState(false)

  async function handleSignOut() {
    setSigningOut(true)
    try {
      await revokeSession()
      await mutate(() => true, undefined, { revalidate: true })
      onNavigate?.()
      router.push('/auth?tab=login')
      router.refresh()
    } finally {
      setSigningOut(false)
    }
  }

  if (!me) return null

  const remaining = Math.max(0, (me.freeScanLimit ?? 3) - (me.scanCount ?? 0))

  return (
    <div className="rounded-lg border border-sidebar-border bg-background/60 p-2.5 text-xs">
      <div className="flex items-center gap-2">
        <UserRound className="size-4 shrink-0 text-primary" aria-hidden="true" />
        <div className="min-w-0 flex-1">
          <p className="truncate font-medium text-foreground">{me.displayName}</p>
          <p className="truncate text-[11px] text-muted-foreground">
            {me.isAnonymous
              ? `${remaining} of ${me.freeScanLimit} free scans left`
              : me.email ?? 'Signed in'}
          </p>
        </div>
      </div>
      <div className="mt-2.5 flex gap-1.5">
        {me.isAnonymous ? (
          <Link
            href="/auth"
            onClick={onNavigate}
            className={cn(buttonVariants({ variant: 'default', size: 'sm' }), 'h-7 w-full text-xs')}
          >
            <LogIn className="size-3.5" aria-hidden="true" />
            Sign in / Sign up
          </Link>
        ) : (
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={signingOut}
            onClick={handleSignOut}
            className="h-7 w-full text-xs"
          >
            <LogOut className="size-3.5" aria-hidden="true" />
            {signingOut ? 'Signing out…' : 'Sign out'}
          </Button>
        )}
      </div>
    </div>
  )
}

function SidebarFooter() {
  return (
    <p className="text-xs leading-relaxed text-muted-foreground">
      Informational only. Not medical advice. Brand-blind by design.
    </p>
  )
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="flex min-h-dvh bg-background">
      <aside className="sticky top-0 hidden h-dvh w-60 shrink-0 flex-col justify-between border-r border-sidebar-border bg-sidebar px-3 py-5 lg:flex">
        <div className="flex flex-col gap-8">
          <Logo href="/dashboard" className="px-2.5" />
          <NavLinks />
        </div>
        <div className="flex flex-col gap-3">
          <AccountCard />
          <div className="flex items-end justify-between gap-2 pl-2.5">
            <SidebarFooter />
            <ThemeToggle className="shrink-0" />
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-border bg-background/90 px-4 backdrop-blur lg:hidden">
          <Logo href="/dashboard" />
          <div className="flex items-center gap-1">
          <ThemeToggle />
          <Sheet open={open} onOpenChange={setOpen}>
            <SheetTrigger className={buttonVariants({ variant: 'ghost', size: 'icon' })} aria-label="Open menu">
              <Menu className="size-5" />
            </SheetTrigger>
            <SheetContent side="left" className="w-72 bg-sidebar px-3 py-5">
              <SheetTitle className="sr-only">Navigation</SheetTitle>
              <div className="flex h-full flex-col justify-between">
                <div className="flex flex-col gap-8">
                  <Logo href="/dashboard" className="px-2.5" />
                  <NavLinks onNavigate={() => setOpen(false)} />
                </div>
                <div className="flex flex-col gap-3 px-2.5">
                  <AccountCard onNavigate={() => setOpen(false)} />
                  <SidebarFooter />
                </div>
              </div>
            </SheetContent>
          </Sheet>
          </div>
        </header>
        <main className="flex-1 px-4 py-6 md:px-8 md:py-10">
          <div className="mx-auto flex w-full max-w-6xl flex-col gap-8">{children}</div>
        </main>
      </div>
    </div>
  )
}
