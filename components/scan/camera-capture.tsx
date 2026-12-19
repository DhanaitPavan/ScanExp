'use client'

import { useEffect, useRef, useState } from 'react'
import { Loader2, SwitchCamera, X } from 'lucide-react'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { PermissionNotice } from './permission-notice'
import { useCamera, type CameraErrorKind } from './use-camera'

type CameraCaptureProps = {
  open: boolean
  count: number
  max: number
  lastPreviewUrl?: string
  onCapture: (file: File) => void
  onClose: () => void
  onError: (kind: CameraErrorKind | null) => void
  onUseLibrary: () => void
  onUseNativeCamera: () => void
}

export function CameraCapture(props: CameraCaptureProps) {
  if (!props.open) return null
  return <CameraOverlay {...props} />
}

function CameraOverlay({
  count,
  max,
  lastPreviewUrl,
  onCapture,
  onClose,
  onError,
  onUseLibrary,
  onUseNativeCamera,
}: CameraCaptureProps) {
  const { videoRef, status, error, facingMode, canSwitch, start, capture, switchCamera } = useCamera()
  const [flash, setFlash] = useState(false)
  const [capturing, setCapturing] = useState(false)
  const closeRef = useRef<HTMLButtonElement>(null)
  const shutterRef = useRef<HTMLButtonElement>(null)
  const full = count >= max

  useEffect(() => {
    void start()
  }, [start])

  useEffect(() => {
    if (status === 'ready') {
      onError(null)
      shutterRef.current?.focus()
    }
    if (status === 'error' && error) onError(error)
  }, [status, error, onError])

  useEffect(() => {
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    closeRef.current?.focus()
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => {
      document.body.style.overflow = previousOverflow
      window.removeEventListener('keydown', onKeyDown)
    }
  }, [onClose])

  async function handleCapture() {
    if (capturing || full) return
    setCapturing(true)
    setFlash(true)
    navigator.vibrate?.(12)
    window.setTimeout(() => setFlash(false), 160)
    const file = await capture()
    setCapturing(false)
    if (file) onCapture(file)
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Camera"
      className="dark fixed inset-0 z-50 flex flex-col bg-background text-foreground"
    >
      <div className="flex items-center justify-between gap-3 px-3 pt-[max(0.75rem,env(safe-area-inset-top))] pb-3">
        <Button
          ref={closeRef}
          type="button"
          variant="ghost"
          size="icon-lg"
          onClick={onClose}
          aria-label="Close camera"
          className="size-11 rounded-full"
        >
          <X className="size-5" aria-hidden="true" />
        </Button>
        <p className="font-mono text-sm tabular-nums text-muted-foreground" aria-live="polite">
          {count} / {max} photos
        </p>
        <Button type="button" onClick={onClose} disabled={count === 0} className="h-11 rounded-full px-5">
          Done
        </Button>
      </div>

      <div className="relative flex-1 overflow-hidden bg-muted">
        <video
          ref={videoRef}
          playsInline
          muted
          autoPlay
          aria-hidden="true"
          className={cn(
            'absolute inset-0 size-full object-cover transition-opacity duration-300',
            facingMode === 'user' && '-scale-x-100',
            status === 'ready' ? 'opacity-100' : 'opacity-0',
          )}
        />

        {status === 'ready' ? <FrameGuide full={full} /> : null}

        {status === 'requesting' || status === 'idle' ? (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 p-6 text-center">
            <Loader2 className="size-6 animate-spin text-primary" aria-hidden="true" />
            <p className="font-medium">Starting camera…</p>
            <p className="max-w-xs text-sm leading-relaxed text-muted-foreground">
              If your browser asks, tap Allow so ScanExp can see the label.
            </p>
          </div>
        ) : null}

        {status === 'error' && error ? (
          <div className="absolute inset-0 flex items-center justify-center overflow-y-auto p-4">
            <PermissionNotice
              kind={error}
              onRetry={() => void start()}
              onUseLibrary={onUseLibrary}
              onUseNativeCamera={onUseNativeCamera}
            />
          </div>
        ) : null}

        <div
          aria-hidden="true"
          className={cn(
            'pointer-events-none absolute inset-0 bg-foreground transition-opacity duration-150',
            flash ? 'opacity-60' : 'opacity-0',
          )}
        />
      </div>

      <div className="grid grid-cols-3 items-center px-6 pt-5 pb-[max(1.25rem,env(safe-area-inset-bottom))]">
        <div className="justify-self-start">
          {lastPreviewUrl ? (
            <button
              type="button"
              onClick={onClose}
              aria-label={`Review ${count} ${count === 1 ? 'photo' : 'photos'}`}
              className="relative block size-12 overflow-hidden rounded-lg border-2 border-foreground/80 outline-none focus-visible:ring-3 focus-visible:ring-ring/60"
            >
              {/* eslint-disable-next-line @next/next/no-img-element -- local object URL preview */}
              <img src={lastPreviewUrl} alt="" className="size-full object-cover" />
              <span className="absolute -top-0 right-0 flex min-w-5 items-center justify-center rounded-bl-md bg-primary px-1 font-mono text-[11px] text-primary-foreground">
                {count}
              </span>
            </button>
          ) : (
            <span className="block size-12" />
          )}
        </div>

        <button
          ref={shutterRef}
          type="button"
          onClick={handleCapture}
          disabled={status !== 'ready' || full || capturing}
          aria-label={full ? 'Photo limit reached' : 'Take photo'}
          className="group flex size-18 items-center justify-center justify-self-center rounded-full border-4 border-foreground/90 outline-none transition-opacity focus-visible:ring-4 focus-visible:ring-ring/60 disabled:opacity-40"
        >
          <span className="size-14 rounded-full bg-foreground transition-transform duration-100 group-active:scale-90" />
        </button>

        <div className="justify-self-end">
          {canSwitch ? (
            <Button
              type="button"
              variant="ghost"
              size="icon-lg"
              onClick={switchCamera}
              disabled={status !== 'ready'}
              aria-label="Switch camera"
              className="size-12 rounded-full"
            >
              <SwitchCamera className="size-6" aria-hidden="true" />
            </Button>
          ) : (
            <span className="block size-12" />
          )}
        </div>
      </div>
    </div>
  )
}

function FrameGuide({ full }: { full: boolean }) {
  return (
    <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center gap-4 p-6">
      <div className="relative w-full max-w-sm flex-1 overflow-hidden rounded-2xl sm:max-h-[32rem]">
        <span className="absolute top-0 left-0 size-8 rounded-tl-2xl border-t-4 border-l-4 border-primary" />
        <span className="absolute top-0 right-0 size-8 rounded-tr-2xl border-t-4 border-r-4 border-primary" />
        <span className="absolute bottom-0 left-0 size-8 rounded-bl-2xl border-b-4 border-l-4 border-primary" />
        <span className="absolute right-0 bottom-0 size-8 rounded-br-2xl border-r-4 border-b-4 border-primary" />
        <span className="scan-sweep absolute inset-x-3 top-0 h-full border-t-2 border-primary/80 [--sweep-distance:100%]" />
      </div>
      <p className="rounded-full bg-background/80 px-4 py-2 text-center text-sm font-medium text-foreground backdrop-blur">
        {full ? 'Photo limit reached. Tap Done to continue.' : 'Fill the frame with the ingredient list. Avoid glare.'}
      </p>
    </div>
  )
}
