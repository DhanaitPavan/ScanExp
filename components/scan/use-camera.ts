'use client'

import { useCallback, useEffect, useRef, useState } from 'react'

export type CameraErrorKind = 'denied' | 'not-found' | 'in-use' | 'insecure' | 'unsupported' | 'unknown'
export type CameraStatus = 'idle' | 'requesting' | 'ready' | 'error'
type FacingMode = 'environment' | 'user'

export function classifyCameraError(err: unknown): CameraErrorKind {
  const name = err && typeof err === 'object' && 'name' in err ? String((err as { name: unknown }).name) : ''
  switch (name) {
    case 'NotAllowedError':
    case 'PermissionDeniedError':
    case 'SecurityError':
      return 'denied'
    case 'NotFoundError':
    case 'DevicesNotFoundError':
    case 'OverconstrainedError':
      return 'not-found'
    case 'NotReadableError':
    case 'TrackStartError':
    case 'AbortError':
      return 'in-use'
    default:
      return 'unknown'
  }
}

export function useCamera() {
  const videoRef = useRef<HTMLVideoElement>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const requestRef = useRef(0)
  const facingRef = useRef<FacingMode>('environment')
  const [status, setStatus] = useState<CameraStatus>('idle')
  const [error, setError] = useState<CameraErrorKind | null>(null)
  const [facingMode, setFacingMode] = useState<FacingMode>('environment')
  const [canSwitch, setCanSwitch] = useState(false)

  const stop = useCallback(() => {
    requestRef.current++
    streamRef.current?.getTracks().forEach((track) => track.stop())
    streamRef.current = null
    if (videoRef.current) videoRef.current.srcObject = null
  }, [])

  const start = useCallback(
    async (mode: FacingMode = facingRef.current) => {
      stop()
      const request = requestRef.current
      setError(null)

      if (!window.isSecureContext) {
        setError('insecure')
        setStatus('error')
        return
      }
      if (!navigator.mediaDevices?.getUserMedia) {
        setError('unsupported')
        setStatus('error')
        return
      }

      setStatus('requesting')
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: mode }, width: { ideal: 1920 }, height: { ideal: 1440 } },
          audio: false,
        })
        // The overlay may have closed or restarted while the permission prompt was open.
        if (request !== requestRef.current) {
          stream.getTracks().forEach((track) => track.stop())
          return
        }
        streamRef.current = stream
        const video = videoRef.current
        if (video) {
          video.srcObject = stream
          await video.play().catch(() => undefined)
        }
        facingRef.current = mode
        setFacingMode(mode)
        setStatus('ready')

        const devices = await navigator.mediaDevices.enumerateDevices().catch(() => [])
        if (request === requestRef.current) {
          setCanSwitch(devices.filter((d) => d.kind === 'videoinput').length > 1)
        }
      } catch (err) {
        if (request !== requestRef.current) return
        setError(classifyCameraError(err))
        setStatus('error')
      }
    },
    [stop],
  )

  const switchCamera = useCallback(() => {
    void start(facingRef.current === 'environment' ? 'user' : 'environment')
  }, [start])

  const capture = useCallback(async () => {
    const video = videoRef.current
    if (!video || !video.videoWidth) return null
    const canvas = document.createElement('canvas')
    canvas.width = video.videoWidth
    canvas.height = video.videoHeight
    const ctx = canvas.getContext('2d')
    if (!ctx) return null
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height)
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.92))
    if (!blob) return null
    return new File([blob], `label-${Date.now()}.jpg`, { type: 'image/jpeg', lastModified: Date.now() })
  }, [])

  useEffect(() => stop, [stop])

  return { videoRef, status, error, facingMode, canSwitch, start, stop, capture, switchCamera }
}
