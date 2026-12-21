'use client'

import { useState } from 'react'
import { Camera, ImagePlus, Upload } from 'lucide-react'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { MAX_IMAGES } from './scan-files'

export function ImageSourcePicker({
  count,
  locked,
  onOpenCamera,
  onOpenLibrary,
  onDropFiles,
}: {
  count: number
  locked: boolean
  onOpenCamera: () => void
  onOpenLibrary: () => void
  onDropFiles: (files: File[]) => void
}) {
  const [dragging, setDragging] = useState(false)
  const full = count >= MAX_IMAGES
  const disabled = locked || full
  const hasImages = count > 0

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault()
        if (!disabled) setDragging(true)
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => {
        e.preventDefault()
        setDragging(false)
        if (!disabled) onDropFiles(Array.from(e.dataTransfer.files))
      }}
      className={cn(
        'group/drop flex flex-col items-center gap-4 rounded-xl border-2 border-dashed text-center transition-all duration-200 ease-out',
        hasImages ? 'p-3 md:p-4' : 'p-3 md:px-6 md:py-10',
        dragging
          ? 'scale-[1.01] border-primary bg-accent/80 shadow-md shadow-primary/10'
          : 'border-border hover:border-primary/40 hover:bg-muted/30',
        disabled && 'opacity-60',
      )}
    >
      {!hasImages ? (
        <div className="hidden flex-col items-center gap-2 md:flex">
          <span
            className={cn(
              'flex size-11 items-center justify-center rounded-full bg-accent text-accent-foreground transition-transform duration-200',
              dragging ? 'scale-110' : 'group-hover/drop:-translate-y-0.5 group-hover/drop:scale-105',
            )}
          >
            <Upload className="size-5" aria-hidden="true" />
          </span>
          <p className="font-medium text-foreground">Drop label photos here, or paste from clipboard</p>
        </div>
      ) : null}

      <div className={cn('grid w-full grid-cols-2 gap-3 md:flex md:w-auto md:justify-center')}>
        <Button
          type="button"
          onClick={onOpenCamera}
          disabled={disabled}
          className={cn(
            'h-auto flex-col gap-2 rounded-xl text-base md:h-10 md:flex-row md:rounded-lg md:px-4 md:text-sm',
            hasImages ? 'py-3' : 'py-6',
          )}
        >
          <Camera className="size-6 md:size-4" aria-hidden="true" />
          {hasImages ? 'Take more' : 'Take photos'}
        </Button>
        <Button
          type="button"
          variant="outline"
          onClick={onOpenLibrary}
          disabled={disabled}
          className={cn(
            'h-auto flex-col gap-2 rounded-xl text-base md:h-10 md:flex-row md:rounded-lg md:px-4 md:text-sm',
            hasImages ? 'py-3' : 'py-6',
          )}
        >
          <ImagePlus className="size-6 md:size-4" aria-hidden="true" />
          {hasImages ? 'Add from library' : 'Upload photos'}
        </Button>
      </div>

      <p className="text-xs leading-relaxed text-pretty text-muted-foreground">
        {full
          ? `You've added the maximum of ${MAX_IMAGES} photos. Remove one to add another.`
          : `Ingredients, warnings and directions · JPEG, PNG or WebP · up to ${MAX_IMAGES} photos, 10 MB each`}
      </p>
    </div>
  )
}
