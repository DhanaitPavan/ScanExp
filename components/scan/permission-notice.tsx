'use client'

import { CameraOff, ImagePlus, Lock, RefreshCw, Smartphone, TriangleAlert, type LucideIcon } from 'lucide-react'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { detectPlatform, isTouchDevice, type Platform } from './scan-files'
import type { CameraErrorKind } from './use-camera'

const COPY: Record<CameraErrorKind, { title: string; body: string; icon: LucideIcon; retry: boolean }> = {
  denied: {
    title: 'Camera access is blocked',
    body: 'ScanExp needs permission to show the camera. Nothing is recorded or sent until you press the shutter.',
    icon: Lock,
    retry: true,
  },
  'not-found': {
    title: 'No camera found',
    body: 'This device does not seem to have a camera available. You can upload photos of the label instead.',
    icon: CameraOff,
    retry: true,
  },
  'in-use': {
    title: 'The camera is busy',
    body: 'Another app or browser tab may be using the camera. Close it, then try again.',
    icon: CameraOff,
    retry: true,
  },
  insecure: {
    title: 'Camera needs a secure connection',
    body: 'Browsers only allow camera access on pages served over HTTPS. Open ScanExp from its secure address.',
    icon: Lock,
    retry: false,
  },
  unsupported: {
    title: 'This browser cannot open the camera',
    body: 'Use your phone’s camera app or upload existing photos instead.',
    icon: CameraOff,
    retry: false,
  },
  unknown: {
    title: 'The camera could not start',
    body: 'Something went wrong while opening the camera. Try again, or upload photos instead.',
    icon: TriangleAlert,
    retry: true,
  },
}

const DENIED_STEPS: Record<Platform, string[]> = {
  ios: [
    'Tap the “aA” icon in the Safari address bar.',
    'Choose Website Settings and set Camera to Allow.',
    'Come back here and tap Try again.',
  ],
  android: [
    'Tap the settings icon to the left of the address bar.',
    'Open Permissions and switch Camera on.',
    'Come back here and tap Try again.',
  ],
  desktop: [
    'Click the camera or lock icon in the address bar.',
    'Set Camera to Allow for this site.',
    'Click Try again below.',
  ],
}

export function cameraErrorTitle(kind: CameraErrorKind) {
  return COPY[kind].title
}

export function PermissionNotice({
  kind,
  onRetry,
  onUseLibrary,
  onUseNativeCamera,
  compact = false,
  className,
}: {
  kind: CameraErrorKind
  onRetry?: () => void
  onUseLibrary: () => void
  onUseNativeCamera?: () => void
  compact?: boolean
  className?: string
}) {
  const copy = COPY[kind]
  const Icon = copy.icon
  const platform = detectPlatform()
  const showNative = Boolean(onUseNativeCamera) && isTouchDevice()

  return (
    <section
      role="alert"
      aria-labelledby={`camera-error-${kind}`}
      className={cn(
        'flex w-full flex-col gap-4 rounded-xl border border-border bg-card text-card-foreground',
        compact ? 'p-4' : 'max-w-md p-5 shadow-lg',
        className,
      )}
    >
      <div className="flex items-start gap-3">
        <span className="flex size-10 shrink-0 items-center justify-center rounded-full bg-destructive/10 text-destructive">
          <Icon className="size-5" aria-hidden="true" />
        </span>
        <div className="flex min-w-0 flex-col gap-1">
          <h2 id={`camera-error-${kind}`} className="font-semibold leading-snug">
            {copy.title}
          </h2>
          <p className="text-sm leading-relaxed text-pretty text-muted-foreground">{copy.body}</p>
        </div>
      </div>

      {kind === 'denied' && !compact ? (
        <div className="flex flex-col gap-2 rounded-lg bg-muted p-3">
          <p className="text-xs font-medium text-foreground">To turn the camera back on</p>
          <ol className="flex list-decimal flex-col gap-1.5 pl-4 text-sm leading-relaxed text-muted-foreground">
            {DENIED_STEPS[platform].map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
          <p className="text-xs leading-relaxed text-muted-foreground">
            If ScanExp is open inside another app or page, open it directly in your browser.
          </p>
        </div>
      ) : null}

      <div className={cn('flex flex-col gap-2', compact && 'sm:flex-row sm:flex-wrap')}>
        {copy.retry && onRetry ? (
          <Button type="button" onClick={onRetry} className="h-11 px-4 sm:h-9">
            <RefreshCw data-icon="inline-start" aria-hidden="true" />
            Try again
          </Button>
        ) : null}
        {showNative ? (
          <Button type="button" variant="outline" onClick={onUseNativeCamera} className="h-11 px-4 sm:h-9">
            <Smartphone data-icon="inline-start" aria-hidden="true" />
            Use phone camera app
          </Button>
        ) : null}
        <Button type="button" variant="outline" onClick={onUseLibrary} className="h-11 px-4 sm:h-9">
          <ImagePlus data-icon="inline-start" aria-hidden="true" />
          Upload photos instead
        </Button>
      </div>
    </section>
  )
}
