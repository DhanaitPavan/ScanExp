'use client'

import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { useCallback, useEffect, useId, useRef, useState } from 'react'
import { Check, Loader2, Sparkles, TriangleAlert, X } from 'lucide-react'
import { mutate } from 'swr'
import { cn } from '@/lib/utils'
import { ApiError } from '@/lib/api/client'
import type { ScanEvent, StreamStage } from '@/lib/api/types'
import { useAuthMe } from '@/lib/data/hooks'
import { CATEGORY_META, STREAM_STAGES } from '@/lib/constants'
import {
  completeImageUpload,
  createScan,
  processScanOcr,
  registerScanImages,
  sendScanChat,
  submitManualText,
  subscribeToScanEvents,
  uploadToPresignedUrl,
} from '@/lib/api/services'
import { PageHeader } from '@/components/shared/page-header'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Label } from '@/components/ui/label'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Textarea } from '@/components/ui/textarea'
import { CameraCapture } from './camera-capture'
import { CategoryPicker, type CategoryChoice } from './category-picker'
import { ImagePreview } from './image-preview'
import { ImageSourcePicker } from './image-source'
import { ImageTray } from './image-tray'
import { cameraErrorTitle, PermissionNotice } from './permission-notice'
import { ReportView } from '@/components/report/report-view'
import { ScanActionBar, type ScanPhase } from './scan-action-bar'
import {
  ACCEPT_ATTR,
  isTouchDevice,
  MAX_IMAGES,
  overallUploadFraction,
  prepareFiles,
  sha256,
  type ImageSource,
  type RejectedFile,
  type SelectedImage,
  type UploadStatus,
} from './scan-files'
import type { CameraErrorKind } from './use-camera'

type Mode = 'photos' | 'text'
type UploadTarget = { imageId: string; uploadUrl: string }
type LiveSession = { scanId: string; targets: Record<string, UploadTarget>; unsubscribe: () => void }

export function NewScanView() {
  const router = useRouter()
  const libraryInputId = useId()
  const libraryInputRef = useRef<HTMLInputElement>(null)
  const nativeCameraInputRef = useRef<HTMLInputElement>(null)
  const imagesRef = useRef<SelectedImage[]>([])
  const sessionRef = useRef<LiveSession | null>(null)

  const [category, setCategory] = useState<CategoryChoice>('auto')
  const [mode, setMode] = useState<Mode>('photos')
  const [images, setImagesState] = useState<SelectedImage[]>([])
  const [rejected, setRejected] = useState<RejectedFile[]>([])
  const [manualText, setManualText] = useState('')
  const [phase, setPhase] = useState<ScanPhase>('idle')
  const [stage, setStage] = useState<StreamStage | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [cameraOpen, setCameraOpen] = useState(false)
  const [cameraError, setCameraError] = useState<CameraErrorKind | null>(null)
  const [previewIndex, setPreviewIndex] = useState<number | null>(null)
  const [completedScanId, setCompletedScanId] = useState<string | null>(null)
  const { data: authMe } = useAuthMe()

  const locked = phase !== 'idle'

  const setImages = useCallback((update: (prev: SelectedImage[]) => SelectedImage[]) => {
    setImagesState((prev) => {
      const next = update(prev)
      imagesRef.current = next
      return next
    })
  }, [])

  const updateUpload = useCallback(
    (id: string, status: UploadStatus, progress?: number) => {
      setImages((prev) =>
        prev.map((img) =>
          img.id === id ? { ...img, upload: { status, progress: progress ?? img.upload.progress } } : img,
        ),
      )
    },
    [setImages],
  )

  const addFiles = useCallback(
    (files: File[], source: ImageSource) => {
      if (files.length === 0) return
      const result = prepareFiles(files, imagesRef.current, source)
      setRejected(result.rejected)
      if (result.accepted.length) {
        setError(null)
        setImages((prev) => [...prev, ...result.accepted])
      }
    },
    [setImages],
  )

  useEffect(() => {
    return () => {
      sessionRef.current?.unsubscribe()
      imagesRef.current.forEach((img) => URL.revokeObjectURL(img.previewUrl))
    }
  }, [])

  useEffect(() => {
    if (mode !== 'photos' || locked) return
    function onPaste(event: ClipboardEvent) {
      const files = Array.from(event.clipboardData?.files ?? []).filter((f) => f.type.startsWith('image/'))
      if (files.length) {
        event.preventDefault()
        addFiles(files, 'library')
      }
    }
    window.addEventListener('paste', onPaste)
    return () => window.removeEventListener('paste', onPaste)
  }, [mode, locked, addFiles])

  function removeImage(id: string) {
    setImages((prev) => {
      const target = prev.find((i) => i.id === id)
      if (target) URL.revokeObjectURL(target.previewUrl)
      return prev.filter((i) => i.id !== id)
    })
    setPreviewIndex((current) => {
      if (current === null) return null
      const remaining = imagesRef.current.length
      if (remaining === 0) return null
      return Math.min(current, remaining - 1)
    })
  }

  function clearImages() {
    imagesRef.current.forEach((img) => URL.revokeObjectURL(img.previewUrl))
    setImages(() => [])
    setRejected([])
  }

  function openLibrary() {
    setCameraOpen(false)
    libraryInputRef.current?.click()
  }

  function openNativeCamera() {
    setCameraOpen(false)
    nativeCameraInputRef.current?.click()
  }

  function openCamera() {
    const supported = typeof navigator !== 'undefined' && Boolean(navigator.mediaDevices?.getUserMedia)
    // Without getUserMedia, the OS camera app is still reachable through a capture input on phones.
    if (!supported && isTouchDevice()) {
      openNativeCamera()
      return
    }
    setCameraOpen(true)
  }

  const closeCamera = useCallback(() => setCameraOpen(false), [])
  const handleCameraError = useCallback((kind: CameraErrorKind | null) => setCameraError(kind), [])
  const handleCapture = useCallback((file: File) => addFiles([file], 'camera'), [addFiles])

  async function uploadImages(ids: string[]) {
    const session = sessionRef.current
    if (!session) return
    const results = await Promise.allSettled(
      ids.map(async (id) => {
        const img = imagesRef.current.find((i) => i.id === id)
        const target = session.targets[id]
        if (!img || !target) throw new Error('Missing upload target')
        updateUpload(id, 'uploading', 0)
        await uploadToPresignedUrl(target.uploadUrl, img.file, {
          onProgress: (fraction) => updateUpload(id, 'uploading', Math.min(fraction, 0.99)),
        })
        await completeImageUpload(session.scanId, target.imageId)
        updateUpload(id, 'done', 1)
      }),
    )
    const failed = ids.filter((_, i) => results[i].status === 'rejected')
    failed.forEach((id) => updateUpload(id, 'failed'))
    if (failed.length) {
      setPhase('upload-failed')
      setError(
        `${failed.length} ${failed.length === 1 ? 'photo' : 'photos'} didn’t upload. Check your connection and retry. Uploaded photos are kept.`,
      )
      return false
    }
    return true
  }

  async function runOcrAndAnalyse(scanId: string) {
    setStage('reading')
    const ocrResult = await processScanOcr(scanId)
    sessionRef.current?.unsubscribe()
    sessionRef.current = null

    if (ocrResult.regionsCreated === 0) {
      router.push(`/scans/${scanId}/review`)
      return
    }

    setStage('identifying')
    await new Promise((r) => setTimeout(r, 250))
    setStage('analysing')
    await sendScanChat(scanId)
    setStage('writing')
    await Promise.all([
      mutate(['scan', scanId]),
      mutate(['scan-chat', scanId]),
      mutate(['auth-me']),
      mutate((key) => Array.isArray(key) && (key[0] === 'scans' || key[0] === 'scans-page' || key[0] === 'stats')),
    ])
    setStage(null)
    setPhase('idle')
    setCompletedScanId(scanId)
  }

  async function runLiveScan() {
    setCompletedScanId(null)
    const created = await createScan({ category: category === 'auto' ? undefined : category, locale: 'en' })
    const scanId = created.scanId

    const unsubscribe = subscribeToScanEvents(
      scanId,
      (event: ScanEvent) => {
        if (event.type === 'stage' && event.stage) setStage(event.stage)
        if (event.type === 'error' && event.data) {
          unsubscribe()
          setStage(null)
          setPhase('idle')
          setError('The scan could not be completed. Try clearer photos or enter the text manually.')
        }
      },
      () => {
        // Transient SSE disconnect should not cancel active HTTP upload/OCR requests.
      },
    )
    sessionRef.current = { scanId, targets: {}, unsubscribe }

    if (mode === 'text') {
      setStage('reading')
      await submitManualText(scanId, manualText, 'ingredients')
      setStage('identifying')
      await new Promise((r) => setTimeout(r, 200))
      setStage('analysing')
      await sendScanChat(scanId, manualText)
      setStage('writing')
      unsubscribe()
      sessionRef.current = null
      await Promise.all([
        mutate(['scan', scanId]),
        mutate(['scan-chat', scanId]),
        mutate(['auth-me']),
        mutate((key) => Array.isArray(key) && (key[0] === 'scans' || key[0] === 'scans-page' || key[0] === 'stats')),
      ])
      setStage(null)
      setPhase('idle')
      setCompletedScanId(scanId)
      return
    }

    setStage('uploading')
    const current = imagesRef.current
    const registrations = await Promise.all(
      current.map(async ({ file }) => ({
        filename: file.name,
        contentType: file.type || 'image/jpeg',
        size: file.size,
        sha256: await sha256(file),
      })),
    )
    const { images: targets } = await registerScanImages(scanId, registrations)
    current.forEach((img, index) => {
      sessionRef.current!.targets[img.id] = targets[index]
    })
    const allUploaded = await uploadImages(current.map((img) => img.id))
    if (allUploaded) {
      await runOcrAndAnalyse(scanId)
    }
  }

  async function retryFailedUploads() {
    const failedIds = imagesRef.current.filter((img) => img.upload.status === 'failed').map((img) => img.id)
    setError(null)
    setPhase('running')
    setStage('uploading')
    const allUploaded = await uploadImages(failedIds)
    const session = sessionRef.current
    if (allUploaded && session) {
      try {
        await runOcrAndAnalyse(session.scanId)
      } catch (err) {
        setStage(null)
        setPhase('idle')
        setError(err instanceof Error ? err.message : 'OCR processing failed. Try clearer photos or type the text.')
      }
    }
  }

  function startOver() {
    sessionRef.current?.unsubscribe()
    sessionRef.current = null
    setImages((prev) => prev.map((img) => ({ ...img, upload: { status: 'queued', progress: 0 } })))
    setStage(null)
    setPhase('idle')
    setError(null)
    setCompletedScanId(null)
  }

  function resetAll() {
    startOver()
    setImages(() => [])
    setManualText('')
  }

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault()
    setError(null)
    if (mode === 'photos' && images.length === 0) {
      setError('Add at least one photo of the label to start.')
      return
    }
    if (mode === 'text' && manualText.trim().length < 3) {
      setError('Paste or type the ingredient list.')
      return
    }
    if (typeof navigator !== 'undefined' && !navigator.onLine) {
      setError('You appear to be offline. Reconnect to start the scan; your photos will stay here.')
      return
    }
    setPhase('running')
    setStage(mode === 'photos' ? 'uploading' : 'reading')
    try {
      await runLiveScan()
    } catch (err) {
      sessionRef.current?.unsubscribe()
      sessionRef.current = null
      setStage(null)
      setPhase('idle')
      setImages((prev) => prev.map((img) => ({ ...img, upload: { status: 'queued', progress: 0 } })))
      if (err instanceof ApiError && err.code === 'auth_required_after_limit') {
        router.push('/auth?reason=limit&next=/scan')
        return
      }
      setError(err instanceof Error ? err.message : 'Something went wrong starting the scan.')
    }
  }

  const visibleStages = mode === 'text' ? STREAM_STAGES.filter((s) => s.id !== 'uploading') : STREAM_STAGES
  const activeIndex = stage ? visibleStages.findIndex((s) => s.id === stage) : -1
  const uploadFraction = overallUploadFraction(images)
  const uploadPercent = Math.round(uploadFraction * 100)
  const uploadedCount = images.filter((img) => img.upload.status === 'done').length
  const failedCount = images.filter((img) => img.upload.status === 'failed').length

  const stageFraction = stage === 'uploading' ? uploadFraction : 0.65
  const overallPercent =
    activeIndex < 0 ? 0 : Math.min(99, Math.round(((activeIndex + stageFraction) / visibleStages.length) * 100))
  const stageLabel = visibleStages[activeIndex]?.label ?? null

  const categoryLabel = category === 'auto' ? 'Auto-detect category' : CATEGORY_META[category].short
  const summary =
    mode === 'photos'
      ? images.length === 0
        ? 'Add photos of the label to begin'
        : `${images.length} ${images.length === 1 ? 'photo' : 'photos'} · ${categoryLabel}`
      : `Typed ingredient list · ${categoryLabel}`

  return (
    <>
      <PageHeader
        title="New scan"
        description="Photograph the ingredient list, warnings and directions. Front-of-pack images are optional; logos and marketing claims are ignored."
      />

      {authMe?.isAnonymous ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-muted/40 px-4 py-3 text-xs">
          <div className="flex items-center gap-2 text-muted-foreground">
            <Sparkles className="size-4 shrink-0 text-primary" aria-hidden="true" />
            <span>
              {authMe.scanCount >= authMe.freeScanLimit ? (
                <strong className="text-foreground">You have used all {authMe.freeScanLimit} free guest scans.</strong>
              ) : (
                <>
                  <strong className="text-foreground">
                    {authMe.freeScanLimit - authMe.scanCount} of {authMe.freeScanLimit}
                  </strong>{' '}
                  free scans remaining without signing in.
                </>
              )}
            </span>
          </div>
          <Link href="/auth?next=/scan" className="font-medium text-primary hover:underline">
            Sign in / Create free account →
          </Link>
        </div>
      ) : null}

      {completedScanId ? (
        <ReportView scanId={completedScanId} embedded onReset={resetAll} />
      ) : (
      <form onSubmit={handleSubmit} className="mx-auto flex w-full max-w-4xl flex-col gap-6 pb-32 lg:pb-0">
        <Card>
          <CardContent className="flex flex-col gap-8">
            <Tabs value={mode} onValueChange={(v) => setMode(v as Mode)}>
              <TabsList className="w-full sm:w-fit">
                <TabsTrigger value="photos" disabled={locked} className="flex-1 sm:flex-none">
                  Photos
                </TabsTrigger>
                <TabsTrigger value="text" disabled={locked} className="flex-1 sm:flex-none">
                  Type or paste
                </TabsTrigger>
              </TabsList>

              <TabsContent value="photos" className="flex flex-col gap-4 pt-4">
                {cameraError && !cameraOpen ? (
                  <div className="relative">
                    <PermissionNotice
                      compact
                      kind={cameraError}
                      onRetry={() => setCameraOpen(true)}
                      onUseLibrary={openLibrary}
                      onUseNativeCamera={openNativeCamera}
                    />
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      onClick={() => setCameraError(null)}
                      aria-label={`Dismiss: ${cameraErrorTitle(cameraError)}`}
                      className="absolute top-2 right-2 size-9"
                    >
                      <X aria-hidden="true" />
                    </Button>
                  </div>
                ) : null}

                <ImageSourcePicker
                  count={images.length}
                  locked={locked}
                  onOpenCamera={openCamera}
                  onOpenLibrary={openLibrary}
                  onDropFiles={(files) => addFiles(files, 'library')}
                />

                {rejected.length > 0 ? (
                  <div
                    role="alert"
                    className="flex items-start gap-3 rounded-lg border border-warning/40 bg-warning/10 p-3 text-sm"
                  >
                    <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warning-foreground" aria-hidden="true" />
                    <div className="flex min-w-0 flex-1 flex-col gap-1">
                      <p className="font-medium text-foreground">
                        {rejected.length === 1 ? '1 file was not added' : `${rejected.length} files were not added`}
                      </p>
                      <ul className="flex flex-col gap-0.5 text-muted-foreground">
                        {rejected.map((r, i) => (
                          <li key={`${r.name}-${i}`} className="break-words">
                            <span className="font-medium text-foreground">{r.name}</span> — {r.reason}
                          </li>
                        ))}
                      </ul>
                    </div>
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon-sm"
                      onClick={() => setRejected([])}
                      aria-label="Dismiss"
                      className="size-8"
                    >
                      <X aria-hidden="true" />
                    </Button>
                  </div>
                ) : null}

                <ImageTray
                  images={images}
                  locked={locked}
                  onRemove={removeImage}
                  onPreview={setPreviewIndex}
                  onClear={clearImages}
                />
              </TabsContent>

              <TabsContent value="text" className="flex flex-col gap-2 pt-4">
                <div className="flex items-baseline justify-between gap-3">
                  <Label htmlFor="manual-text">Ingredient list</Label>
                  <span className="font-mono text-xs text-muted-foreground tabular-nums">
                    {manualText.length.toLocaleString()} chars
                  </span>
                </div>
                <Textarea
                  id="manual-text"
                  value={manualText}
                  onChange={(e) => setManualText(e.target.value)}
                  disabled={locked}
                  rows={8}
                  placeholder="Ingredients: Water, Glycerin, ..."
                  className="font-mono text-base md:text-sm"
                />
                <p className="text-xs text-muted-foreground">
                  Useful when the label is curved, glossy or too small to photograph clearly.
                </p>
              </TabsContent>
            </Tabs>

            <CategoryPicker value={category} disabled={locked} onChange={setCategory} />

            {error ? (
              <p role="alert" className="flex items-start gap-2 text-sm text-destructive">
                <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                {error}
              </p>
            ) : null}

            <ScanActionBar
              phase={phase}
              summary={summary}
              stageLabel={stageLabel}
              overallPercent={overallPercent}
              failedCount={failedCount}
              onRetry={retryFailedUploads}
              onStartOver={startOver}
            />

            {phase === 'running' ? (
              <div
                aria-live="polite"
                className="animate-fade-up flex flex-col gap-4 rounded-xl border border-primary/30 bg-gradient-to-br from-primary/10 via-primary/5 to-transparent p-4 shadow-sm shadow-primary/10"
              >
                <div className="flex items-center justify-between gap-3">
                  <div className="flex items-center gap-2.5">
                    <span className="flex size-8 items-center justify-center rounded-full bg-primary/15 text-primary">
                      <Sparkles className="size-4 animate-pulse" aria-hidden="true" />
                    </span>
                    <div>
                      <p className="text-sm font-semibold text-foreground">
                        {stageLabel ?? 'Thinking…'}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        ScanExp AI is reading your label and checking the latest data
                        <span className="ml-1 inline-flex gap-0.5 align-middle" aria-hidden="true">
                          <span className="size-1 animate-bounce rounded-full bg-primary [animation-delay:-0.3s]" />
                          <span className="size-1 animate-bounce rounded-full bg-primary [animation-delay:-0.15s]" />
                          <span className="size-1 animate-bounce rounded-full bg-primary" />
                        </span>
                      </p>
                    </div>
                  </div>
                  <span className="font-mono text-xs font-medium text-primary tabular-nums">
                    {overallPercent}%
                  </span>
                </div>

                <div className="relative h-2 w-full overflow-hidden rounded-full bg-primary/15">
                  <div
                    className="ai-shimmer-bar relative h-full overflow-hidden rounded-full bg-primary transition-[width] duration-300 ease-out"
                    style={{ width: `${Math.max(8, overallPercent)}%` }}
                  />
                </div>

                <div className="flex flex-wrap gap-2">
                  {visibleStages.map((s, idx) => {
                    const done = activeIndex > idx
                    const current = activeIndex === idx
                    return (
                      <span
                        key={s.id}
                        className={cn(
                          'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs transition-colors',
                          done && 'border-primary/40 bg-primary/15 text-foreground',
                          current && 'border-primary bg-background font-medium text-primary shadow-xs',
                          !done && !current && 'border-border/70 bg-background/50 text-muted-foreground',
                        )}
                      >
                        {done ? (
                          <Check className="size-3 text-primary" aria-hidden="true" />
                        ) : current ? (
                          <Loader2 className="size-3 animate-spin text-primary" aria-hidden="true" />
                        ) : (
                          <span className="size-1.5 rounded-full bg-muted-foreground/50" aria-hidden="true" />
                        )}
                        {s.label}
                      </span>
                    )
                  })}
                </div>
              </div>
            ) : null}
          </CardContent>
        </Card>

        <input
          ref={libraryInputRef}
          id={libraryInputId}
          type="file"
          accept={ACCEPT_ATTR}
          multiple
          className="sr-only"
          tabIndex={-1}
          aria-hidden="true"
          onChange={(e) => {
            addFiles(Array.from(e.target.files ?? []), 'library')
            e.target.value = ''
          }}
        />
        <input
          ref={nativeCameraInputRef}
          type="file"
          accept="image/*"
          capture="environment"
          className="sr-only"
          tabIndex={-1}
          aria-hidden="true"
          onChange={(e) => {
            addFiles(Array.from(e.target.files ?? []), 'camera')
            e.target.value = ''
          }}
        />
      </form>
      )}

      <CameraCapture
        open={cameraOpen}
        count={images.length}
        max={MAX_IMAGES}
        lastPreviewUrl={images.at(-1)?.previewUrl}
        onCapture={handleCapture}
        onClose={closeCamera}
        onError={handleCameraError}
        onUseLibrary={openLibrary}
        onUseNativeCamera={openNativeCamera}
      />

      <ImagePreview
        images={images}
        index={previewIndex}
        canRemove={!locked}
        onIndexChange={setPreviewIndex}
        onRemove={removeImage}
        onClose={() => setPreviewIndex(null)}
      />
    </>
  )
}
