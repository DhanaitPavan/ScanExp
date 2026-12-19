'use client'

import { useRouter } from 'next/navigation'
import { useCallback, useEffect, useId, useRef, useState } from 'react'
import { TriangleAlert, X } from 'lucide-react'
import type { ScanEvent, StreamStage } from '@/lib/api/types'
import { CATEGORY_META, STREAM_STAGES } from '@/lib/constants'
import { isSampleMode } from '@/lib/data/hooks'
import {
  completeImageUpload,
  createScan,
  registerScanImages,
  submitManualText,
  subscribeToScanEvents,
  uploadToPresignedUrl,
} from '@/lib/api/services'
import { SAMPLE_SCAN_ID } from '@/lib/sample-data'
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
import { ScanActionBar, type ScanPhase } from './scan-action-bar'
import { ScanProgress } from './scan-progress'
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
  const timersRef = useRef<number[]>([])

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
    const timers = timersRef.current
    return () => {
      timers.forEach((t) => window.clearTimeout(t))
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

  function schedule(fn: () => void, delay: number) {
    timersRef.current.push(window.setTimeout(fn, delay))
  }

  function finishSampleStages(stages: StreamStage[]) {
    stages.forEach((s, i) => schedule(() => setStage(s), i * 900))
    schedule(() => router.push(`/scans/${SAMPLE_SCAN_ID}/review`), stages.length * 900 + 400)
  }

  function runSampleSimulation() {
    if (mode === 'text') {
      finishSampleStages(['reading', 'identifying'])
      return
    }
    const progress = new Map(imagesRef.current.map((img) => [img.id, 0]))
    const tick = () => {
      let allDone = true
      for (const [id, value] of progress) {
        if (value >= 1) continue
        const next = Math.min(1, value + 0.05 + Math.random() * 0.12)
        progress.set(id, next)
        updateUpload(id, next >= 1 ? 'done' : 'uploading', next)
        if (next < 1) allDone = false
      }
      if (allDone) finishSampleStages(['reading', 'identifying'])
      else schedule(tick, 140)
    }
    tick()
  }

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
    }
  }

  async function runLiveScan() {
    const created = await createScan({ category: category === 'auto' ? undefined : category, locale: 'en' })
    const scanId = created.scanId

    const unsubscribe = subscribeToScanEvents(scanId, (event: ScanEvent) => {
      if (event.type === 'stage' && event.stage) setStage(event.stage)
      if (event.type === 'needs_input' || event.type === 'done') {
        unsubscribe()
        router.push(`/scans/${scanId}/review`)
      }
      if (event.type === 'error') {
        unsubscribe()
        setStage(null)
        setPhase('idle')
        setError('The scan could not be completed. Try clearer photos or enter the text manually.')
      }
    })
    sessionRef.current = { scanId, targets: {}, unsubscribe }

    if (mode === 'text') {
      await submitManualText(scanId, manualText, 'ingredients')
      return
    }

    setStage('uploading')
    const current = imagesRef.current
    const registrations = await Promise.all(
      current.map(async ({ file }) => ({
        filename: file.name,
        contentType: file.type || 'image/heic',
        size: file.size,
        sha256: await sha256(file),
      })),
    )
    const { images: targets } = await registerScanImages(scanId, registrations)
    current.forEach((img, index) => {
      sessionRef.current!.targets[img.id] = targets[index]
    })
    await uploadImages(current.map((img) => img.id))
  }

  async function retryFailedUploads() {
    const failedIds = imagesRef.current.filter((img) => img.upload.status === 'failed').map((img) => img.id)
    setError(null)
    setPhase('running')
    setStage('uploading')
    await uploadImages(failedIds)
  }

  function startOver() {
    sessionRef.current?.unsubscribe()
    sessionRef.current = null
    setImages((prev) => prev.map((img) => ({ ...img, upload: { status: 'queued', progress: 0 } })))
    setStage(null)
    setPhase('idle')
    setError(null)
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
    if (!isSampleMode && typeof navigator !== 'undefined' && !navigator.onLine) {
      setError('You appear to be offline. Reconnect to start the scan; your photos will stay here.')
      return
    }
    setPhase('running')
    setStage(mode === 'photos' ? 'uploading' : 'reading')
    if (isSampleMode) {
      runSampleSimulation()
      return
    }
    try {
      await runLiveScan()
    } catch (err) {
      sessionRef.current?.unsubscribe()
      sessionRef.current = null
      setStage(null)
      setPhase('idle')
      setImages((prev) => prev.map((img) => ({ ...img, upload: { status: 'queued', progress: 0 } })))
      setError(err instanceof Error ? err.message : 'Something went wrong starting the scan.')
    }
  }

  const visibleStages = mode === 'text' ? STREAM_STAGES.filter((s) => s.id !== 'uploading') : STREAM_STAGES
  const activeIndex = stage ? visibleStages.findIndex((s) => s.id === stage) : -1
  const uploadFraction = overallUploadFraction(images)
  const uploadPercent = Math.round(uploadFraction * 100)
  const uploadedCount = images.filter((img) => img.upload.status === 'done').length
  const failedCount = images.filter((img) => img.upload.status === 'failed').length

  // The scan pauses for review after identification, so progress here covers the steps up to that point.
  const preReviewStages = visibleStages.filter((s) => ['uploading', 'reading', 'identifying'].includes(s.id))
  const preReviewIndex = stage ? preReviewStages.findIndex((s) => s.id === stage) : -1
  const stageFraction = stage === 'uploading' ? uploadFraction : 0.5
  const overallPercent =
    preReviewIndex < 0 ? 0 : Math.round(((preReviewIndex + stageFraction) / preReviewStages.length) * 100)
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

      <form onSubmit={handleSubmit} className="grid gap-6 pb-32 lg:grid-cols-[1fr_20rem] lg:pb-0">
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
          </CardContent>
        </Card>

        <ScanProgress
          stages={visibleStages}
          activeIndex={activeIndex}
          uploadPercent={uploadPercent}
          uploadedCount={uploadedCount}
          totalImages={images.length}
        />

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
