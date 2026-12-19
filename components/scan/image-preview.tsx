'use client'

import { useEffect, useRef } from 'react'
import { ChevronLeft, ChevronRight, Trash2, X } from 'lucide-react'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { ImageThumb } from './image-tray'
import { formatBytes, type SelectedImage } from './scan-files'

export function ImagePreview({
  images,
  index,
  canRemove,
  onIndexChange,
  onRemove,
  onClose,
}: {
  images: SelectedImage[]
  index: number | null
  canRemove: boolean
  onIndexChange: (index: number) => void
  onRemove: (id: string) => void
  onClose: () => void
}) {
  if (index === null || !images[index]) return null
  return (
    <PreviewDialog
      images={images}
      index={index}
      canRemove={canRemove}
      onIndexChange={onIndexChange}
      onRemove={onRemove}
      onClose={onClose}
    />
  )
}

function PreviewDialog({
  images,
  index,
  canRemove,
  onIndexChange,
  onRemove,
  onClose,
}: {
  images: SelectedImage[]
  index: number
  canRemove: boolean
  onIndexChange: (index: number) => void
  onRemove: (id: string) => void
  onClose: () => void
}) {
  const closeRef = useRef<HTMLButtonElement>(null)
  const touchStartX = useRef<number | null>(null)
  const image = images[index]
  const hasPrev = index > 0
  const hasNext = index < images.length - 1

  useEffect(() => {
    const previousOverflow = document.body.style.overflow
    const previousFocus = document.activeElement as HTMLElement | null
    document.body.style.overflow = 'hidden'
    closeRef.current?.focus()
    return () => {
      document.body.style.overflow = previousOverflow
      previousFocus?.focus?.()
    }
  }, [])

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') onClose()
      if (event.key === 'ArrowLeft' && hasPrev) onIndexChange(index - 1)
      if (event.key === 'ArrowRight' && hasNext) onIndexChange(index + 1)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [hasNext, hasPrev, index, onClose, onIndexChange])

  function handleTouchEnd(event: React.TouchEvent) {
    if (touchStartX.current === null) return
    const delta = event.changedTouches[0].clientX - touchStartX.current
    touchStartX.current = null
    if (delta > 50 && hasPrev) onIndexChange(index - 1)
    if (delta < -50 && hasNext) onIndexChange(index + 1)
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`Photo ${index + 1} of ${images.length}`}
      className="dark fixed inset-0 z-50 flex flex-col bg-background text-foreground"
    >
      <div className="flex items-center justify-between gap-3 px-3 pt-[max(0.75rem,env(safe-area-inset-top))] pb-3">
        <Button
          ref={closeRef}
          type="button"
          variant="ghost"
          size="icon-lg"
          onClick={onClose}
          aria-label="Close preview"
          className="size-11 rounded-full"
        >
          <X className="size-5" aria-hidden="true" />
        </Button>
        <div className="flex min-w-0 flex-col items-center">
          <p className="font-mono text-sm tabular-nums">
            {index + 1} / {images.length}
          </p>
          <p className="max-w-[50vw] truncate text-xs text-muted-foreground">
            {image.source === 'camera' ? 'Camera' : image.file.name} · {formatBytes(image.file.size)}
          </p>
        </div>
        {canRemove ? (
          <Button
            type="button"
            variant="ghost"
            size="icon-lg"
            onClick={() => onRemove(image.id)}
            aria-label={`Delete photo ${index + 1}`}
            className="size-11 rounded-full text-destructive hover:text-destructive"
          >
            <Trash2 className="size-5" aria-hidden="true" />
          </Button>
        ) : (
          <span className="block size-11" />
        )}
      </div>

      <div
        className="relative flex flex-1 items-center justify-center overflow-hidden px-2"
        onTouchStart={(e) => {
          touchStartX.current = e.touches[0].clientX
        }}
        onTouchEnd={handleTouchEnd}
      >
        <div className="flex size-full items-center justify-center">
          <ImageThumb key={image.id} image={image} alt={`Label photo ${index + 1}`} className="object-contain" />
        </div>

        {hasPrev ? (
          <Button
            type="button"
            variant="secondary"
            size="icon-lg"
            onClick={() => onIndexChange(index - 1)}
            aria-label="Previous photo"
            className="absolute left-3 hidden size-11 rounded-full md:inline-flex"
          >
            <ChevronLeft className="size-5" aria-hidden="true" />
          </Button>
        ) : null}
        {hasNext ? (
          <Button
            type="button"
            variant="secondary"
            size="icon-lg"
            onClick={() => onIndexChange(index + 1)}
            aria-label="Next photo"
            className="absolute right-3 hidden size-11 rounded-full md:inline-flex"
          >
            <ChevronRight className="size-5" aria-hidden="true" />
          </Button>
        ) : null}
      </div>

      {images.length > 1 ? (
        <ul
          className="flex justify-center gap-2 overflow-x-auto px-4 pt-4 pb-[max(1rem,env(safe-area-inset-bottom))]"
          aria-label="All photos"
        >
          {images.map((img, i) => (
            <li key={img.id} className="shrink-0">
              <button
                type="button"
                onClick={() => onIndexChange(i)}
                aria-label={`Show photo ${i + 1}`}
                aria-current={i === index ? 'true' : undefined}
                className={cn(
                  'block size-12 overflow-hidden rounded-md border-2 outline-none transition-opacity focus-visible:ring-3 focus-visible:ring-ring/60',
                  i === index ? 'border-primary opacity-100' : 'border-transparent opacity-60 hover:opacity-100',
                )}
              >
                <ImageThumb image={img} alt="" />
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <div className="pb-[max(1rem,env(safe-area-inset-bottom))]" />
      )}
    </div>
  )
}
