import Link from 'next/link'
import { ArrowRight } from 'lucide-react'
import { Logo } from '@/components/brand/logo'
import { LabelSpecimen } from '@/components/landing/label-specimen'
import { CategoryIcon } from '@/components/shared/category-icon'
import { ThemeToggle } from '@/components/theme/theme-toggle'
import { buttonVariants } from '@/components/ui/button'
import { CATEGORIES, CATEGORY_META, STREAM_STAGES } from '@/lib/constants'
import { cn } from '@/lib/utils'

const PRINCIPLES = [
  {
    title: 'Every claim is cited',
    body: 'Each finding links to the exact retrieved passage it came from. If no source supports a claim, it is not shown.',
  },
  {
    title: 'No single safety score',
    body: 'Ingredients get one of five plain levels with the rule trace behind them, plus a separate evidence grade.',
  },
  {
    title: 'Gaps are stated, not filled',
    body: 'When evidence is missing, the report says so. Natural is never treated as automatically safe.',
  },
  {
    title: 'Brand-blind by design',
    body: 'Logos and marketing claims are ignored. Only the printed ingredient and warning text is analysed.',
  },
]

export default function LandingPage() {
  return (
    <div className="flex min-h-dvh flex-col bg-background">
      <header className="border-b border-border">
        <div className="mx-auto flex h-16 w-full max-w-6xl items-center justify-between px-4 md:px-8">
          <Logo />
          <nav aria-label="Primary" className="flex items-center gap-1">
            <Link href="#how" className={cn(buttonVariants({ variant: 'ghost' }), 'hidden sm:inline-flex')}>
              How it works
            </Link>
            <Link href="/dashboard" className={buttonVariants({ variant: 'ghost' })}>
              Dashboard
            </Link>
            <Link href="/scan" className={buttonVariants()}>
              Start a scan
            </Link>
            <ThemeToggle />
          </nav>
        </div>
      </header>

      <main className="flex-1">
        <section className="mx-auto grid w-full max-w-6xl items-center gap-14 px-4 py-16 md:px-8 lg:grid-cols-[1.05fr_1fr] lg:py-24">
          <div className="flex flex-col gap-6">
            <p className="font-mono text-xs tracking-widest text-primary uppercase">Ingredient intelligence</p>
            <h1 className="text-4xl font-semibold tracking-tight text-balance md:text-5xl lg:text-6xl">
              Read the label. Get the evidence.
            </h1>
            <p className="max-w-xl text-lg leading-relaxed text-pretty text-muted-foreground">
              Photograph any product label. ScanExp reads the ingredients, matches them to authoritative sources and
              returns a cited report on what each one does, what the evidence says, and where the evidence runs out.
            </p>
            <div className="flex flex-wrap items-center gap-3">
              <Link href="/scan" className={cn(buttonVariants({ size: 'lg' }), 'h-11 px-5 text-base')}>
                Scan a label <ArrowRight data-icon="inline-end" />
              </Link>
              <Link
                href="/scans/sample-001/report"
                className={cn(buttonVariants({ variant: 'outline', size: 'lg' }), 'h-11 px-5 text-base')}
              >
                View a sample report
              </Link>
            </div>
            <p className="text-sm text-muted-foreground">Informational only. Not medical advice.</p>
          </div>
          <LabelSpecimen />
        </section>

        <section id="how" className="border-y border-border bg-muted">
          <div className="mx-auto flex w-full max-w-6xl flex-col gap-10 px-4 py-16 md:px-8">
            <div className="flex max-w-2xl flex-col gap-3">
              <h2 className="text-2xl font-semibold tracking-tight text-balance md:text-3xl">
                From photo to cited report
              </h2>
              <p className="leading-relaxed text-pretty text-muted-foreground">
                Each step streams live, and you can correct what the scanner read before any analysis runs.
              </p>
            </div>
            <ol className="grid gap-px overflow-hidden rounded-xl border border-border bg-border sm:grid-cols-2 lg:grid-cols-3">
              {STREAM_STAGES.map((stage, index) => (
                <li key={stage.id} className="flex flex-col gap-2 bg-background p-5">
                  <span className="font-mono text-xs text-primary">Step {index + 1}</span>
                  <span className="font-medium text-foreground">{stage.label}</span>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section className="mx-auto flex w-full max-w-6xl flex-col gap-10 px-4 py-16 md:px-8">
          <div className="flex max-w-2xl flex-col gap-3">
            <h2 className="text-2xl font-semibold tracking-tight text-balance md:text-3xl">
              One scanner, five evidence lenses
            </h2>
            <p className="leading-relaxed text-pretty text-muted-foreground">
              A skin cream and a supplement need different questions. ScanExp detects the category and applies the
              matching exposure model and sources.
            </p>
          </div>
          <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {CATEGORIES.map((category) => (
              <li key={category} className="flex flex-col gap-3 rounded-xl border border-border bg-card p-5">
                <CategoryIcon category={category} />
                <span className="font-medium text-foreground">{CATEGORY_META[category].short}</span>
                <span className="text-sm leading-relaxed text-muted-foreground">{CATEGORY_META[category].exposure}</span>
              </li>
            ))}
          </ul>
        </section>

        <section className="border-t border-border">
          <div className="mx-auto grid w-full max-w-6xl gap-10 px-4 py-16 md:px-8 lg:grid-cols-[1fr_2fr]">
            <h2 className="text-2xl font-semibold tracking-tight text-balance md:text-3xl">
              Built to be honest about uncertainty
            </h2>
            <dl className="grid gap-8 sm:grid-cols-2">
              {PRINCIPLES.map((p) => (
                <div key={p.title} className="flex flex-col gap-2">
                  <dt className="font-medium text-foreground">{p.title}</dt>
                  <dd className="text-sm leading-relaxed text-pretty text-muted-foreground">{p.body}</dd>
                </div>
              ))}
            </dl>
          </div>
        </section>
      </main>

      <footer className="border-t border-border">
        <div className="mx-auto flex w-full max-w-6xl flex-col gap-3 px-4 py-8 text-sm text-muted-foreground md:flex-row md:items-center md:justify-between md:px-8">
          <Logo />
          <p className="max-w-xl leading-relaxed text-pretty">
            ScanExp provides information, not medical advice. For questions about medicines, allergies or a reaction,
            talk to a pharmacist or clinician.
          </p>
        </div>
      </footer>
    </div>
  )
}
