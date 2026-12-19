'use client'

import { useState } from 'react'
import { Check, FileImage, TriangleAlert, X } from 'lucide-react'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { MAX_IMAGES, type SelectedImage } from './scan-files'

export function ImageThumb({ image, alt, className }: { image: SelectedImage; alt: string; className?: string }) {
  const [failed, setFailed] = useState(false)
  if (failed) {
    // HEIC can't be decoded by most non-Apple browsers, but it still uploads fine.
    return (
      <span className={cn('flex size-full flex-col items-center justify-center gap-1 text-muted-foreground', className)}>
        <FileImage className="size-6" aria-hidden="true" />
        <span className="max-w-full truncate px-2 font-mono text-[10px] uppercase">
          {image.file.name.split('.').pop()}
        </span>
        <span className="sr-only">{alt}, preview unavailable</span>
      </span>
    )
  }
  return (
    // eslint-disable-next-line @next/next/no-img-element -- local object URL preview
    <img src={image.previewUrl} alt={alt} onError={() => setFailed(true)} className={cn('size-full object-cover', className)} />
  )
}

export function ImageTray({
  images,
  locked,
  onRemove,
  onPreview,
  onClear,
}: {
  images: SelectedImage[]
  locked: boolean
  onRemove: (id: string) => void
  onPreview: (index: number) => void
  onClear: () => void
}) {
  if (images.length === 0) return null

  return (
    <section aria-labelledby="selected-photos" className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-3">
        <h2 id="selected-photos" className="text-sm font-medium">
          Photos{' '}
          <span className="font-mono text-muted-foreground tabular-nums">
            {images.length}/{MAX_IMAGES}
          </span>
        </h2>
        {!locked ? (
          <Button type="button" variant="ghost" size="sm" onClick={onClear} className="h-9 px-3 sm:h-7">
            Clear all
          </Button>
        ) : null}
      </div>

      <ul className="grid grid-cols-3 gap-2.5 sm:grid-cols-4 lg:grid-cols-6">
        {images.map((img, index) => {
          const { status, progress } = img.upload
          const percent = Math.round(progress * 100)
          return (
            <li
              key={img.id}
              className={cn(
                'relative aspect-[3/4] overflow-hidden rounded-lg border bg-muted',
                status === 'failed' ? 'border-destructive' : 'border-border',
              )}
            >
              <button
                type="button"
                onClick={() => onPreview(index)}
                aria-label={`Preview photo ${index + 1}`}
                className="block size-full outline-none focus-visible:ring-3 focus-visible:ring-ring/60 focus-visible:ring-inset"
              >
                <ImageThumb image={img} alt={`Label photo ${index + 1}`} />
              </button>

              <span className="pointer-events-none absolute top-1.5 left-1.5 rounded-md bg-background/90 px-1.5 py-0.5 font-mono text-[11px] text-foreground tabular-nums shadow-sm">
                {index + 1}
              </span>

              {!locked ? (
                <button
                  type="button"
                  onClick={() => onRemove(img.id)}
                  aria-label={`Remove photo ${index + 1}`}
                  className="absolute top-1 right-1 flex size-8 items-center justify-center rounded-full bg-background/90 text-foreground shadow-sm outline-none transition-colors hover:bg-background focus-visible:ring-3 focus-visible:ring-ring/60"
                >
                  <X className="size-4" aria-hidden="true" />
                </button>
              ) : null}

              {status === 'uploading' ? (
                <div className="pointer-events-none absolute inset-x-0 bottom-0 flex flex-col gap-1 bg-background/85 px-2 py-1.5 backdrop-blur-sm">
                  <span className="font-mono text-[11px] text-foreground tabular-nums">{percent}%</span>
                  <span className="h-1 w-full overflow-hidden rounded-full bg-muted">
                    <span className="block h-full bg-primary transition-[width] duration-200" style={{ width: `${percent}%` }} />
                  </span>
                  <span className="sr-only">Uploading photo {index + 1}</span>
                </div>
              ) : null}

              {status === 'done' ? (
                <span className="pointer-events-none absolute right-1.5 bottom-1.5 flex size-6 items-center justify-center rounded-full bg-primary text-primary-foreground shadow-sm">
                  <Check className="size-3.5" aria-hidden="true" />
                  <span className="sr-only">Photo {index + 1} uploaded</span>
                </span>
              ) : null}

              {status === 'failed' ? (
                <span className="pointer-events-none absolute inset-x-0 bottom-0 flex items-center gap-1 bg-background/90 px-2 py-1.5 text-[11px] font-medium text-destructive">
                  <TriangleAlert className="size-3.5" aria-hidden="true" />
                  Upload failed
                </span>
              ) : null}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
