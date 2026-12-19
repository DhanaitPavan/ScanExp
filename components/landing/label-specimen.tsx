import { cn } from '@/lib/utils'
import { ConcernBadge, EvidenceBadge } from '@/components/shared/badges'

const WORDS: { text: string; state?: 'resolved' | 'flag' | 'low' }[] = [
  { text: 'Velarine,', state: 'resolved' },
  { text: 'Corvanol Glycerate,', state: 'resolved' },
  { text: 'Tessic Acid (2%),', state: 'flag' },
  { text: 'Mirolate Sodium,', state: 'resolved' },
  { text: 'Fennex Root Extract,', state: 'resolved' },
  { text: 'Fragrance,', state: 'resolved' },
  { text: 'Ostre11in-4.', state: 'low' },
]

export function LabelSpecimen() {
  return (
    <div className="relative mx-auto w-full max-w-md">
      <div
        className="relative overflow-hidden rounded-2xl border border-border bg-card p-6 shadow-sm"
        style={{ ['--sweep-distance' as string]: '300px' }}
      >
        <div className="flex items-center justify-between border-b border-dashed border-border pb-3">
          <span className="font-mono text-[11px] tracking-widest text-muted-foreground uppercase">
            Image 2 of 3 · back panel
          </span>
          <span className="font-mono text-[11px] text-muted-foreground">OCR 0.88</span>
        </div>

        <p className="mt-4 font-mono text-[11px] font-semibold tracking-widest text-foreground uppercase">
          Ingredients
        </p>
        <p className="mt-2 font-mono text-sm leading-7 text-foreground">
          {WORDS.map((word) => (
            <span key={word.text}>
              <span
                className={cn(
                  'rounded-sm px-0.5 box-decoration-clone',
                  word.state === 'resolved' && 'bg-accent text-accent-foreground',
                  word.state === 'flag' && 'bg-warning/25 text-warning-foreground ring-1 ring-warning/60',
                  word.state === 'low' && 'underline decoration-destructive decoration-wavy underline-offset-4',
                )}
              >
                {word.text}
              </span>{' '}
            </span>
          ))}
        </p>

        <p className="mt-5 font-mono text-[11px] font-semibold tracking-widest text-foreground uppercase">Warnings</p>
        <p className="mt-2 font-mono text-sm leading-7 text-muted-foreground">
          For external use only. Use sun protection during use.
        </p>

        <div
          aria-hidden="true"
          className="scan-sweep pointer-events-none absolute inset-x-0 top-12 h-10 border-b-2 border-primary bg-gradient-to-b from-transparent to-primary/10"
        />
      </div>

      <div className="relative z-10 mt-3 ml-auto w-full sm:-mt-6 sm:w-[88%] rounded-xl border border-border bg-card p-4 shadow-lg md:-mr-10">
        <div className="flex items-start justify-between gap-3">
          <div className="flex flex-col gap-0.5">
            <span className="text-sm font-semibold text-foreground">Tessic acid</span>
            <span className="font-mono text-[11px] text-muted-foreground">INCI · TESSIC ACID · pos 3</span>
          </div>
          <EvidenceBadge grade="moderate" />
        </div>
        <p className="mt-3 text-sm leading-relaxed text-pretty text-foreground">
          At the stated 2%, linked to increased UV sensitivity.{' '}
          <span className="inline-flex h-5 items-center rounded border border-primary/25 bg-accent px-1.5 align-baseline font-mono text-[11px] font-medium text-accent-foreground">
            SR-003
          </span>
        </p>
        <div className="mt-3">
          <ConcernBadge level="caution" size="sm" />
        </div>
      </div>
      <p className="mt-3 text-center text-xs text-muted-foreground">Illustration with fictional ingredients.</p>
    </div>
  )
}
