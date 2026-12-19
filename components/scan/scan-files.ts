export const MAX_IMAGES = 6
export const MAX_BYTES = 10 * 1024 * 1024
export const ACCEPTED_TYPES = ['image/jpeg', 'image/png', 'image/heic', 'image/heif', 'image/webp']
export const ACCEPT_ATTR = [...ACCEPTED_TYPES, '.heic', '.heif'].join(',')

export type UploadStatus = 'queued' | 'uploading' | 'done' | 'failed'
export type ImageSource = 'camera' | 'library'

export type SelectedImage = {
  id: string
  file: File
  previewUrl: string
  source: ImageSource
  upload: { status: UploadStatus; progress: number }
}

export type RejectedFile = { name: string; reason: string }

export function formatBytes(bytes: number) {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function isAcceptedImage(file: File) {
  if (ACCEPTED_TYPES.includes(file.type)) return true
  // Some browsers report an empty MIME type for HEIC files from iPhones.
  return file.type === '' && /\.(heic|heif)$/i.test(file.name)
}

function fingerprint(file: File) {
  return `${file.name}:${file.size}:${file.lastModified}`
}

function newId() {
  return typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(36).slice(2)}`
}

export function prepareFiles(files: File[], existing: SelectedImage[], source: ImageSource) {
  const accepted: SelectedImage[] = []
  const rejected: RejectedFile[] = []
  const seen = new Set(existing.map((img) => fingerprint(img.file)))
  let room = MAX_IMAGES - existing.length

  for (const file of files) {
    if (!isAcceptedImage(file)) {
      rejected.push({ name: file.name, reason: 'Unsupported format. Use JPEG, PNG, HEIC or WebP.' })
      continue
    }
    if (file.size > MAX_BYTES) {
      rejected.push({ name: file.name, reason: `Too large (${formatBytes(file.size)}). The limit is 10 MB.` })
      continue
    }
    const fp = fingerprint(file)
    if (seen.has(fp)) {
      rejected.push({ name: file.name, reason: 'Already added.' })
      continue
    }
    if (room <= 0) {
      rejected.push({ name: file.name, reason: `Skipped. A scan holds up to ${MAX_IMAGES} photos.` })
      continue
    }
    seen.add(fp)
    room--
    accepted.push({
      id: newId(),
      file,
      previewUrl: URL.createObjectURL(file),
      source,
      upload: { status: 'queued', progress: 0 },
    })
  }

  return { accepted, rejected }
}

export function overallUploadFraction(images: SelectedImage[]) {
  const total = images.reduce((sum, img) => sum + img.file.size, 0)
  if (total === 0) return 0
  const loaded = images.reduce((sum, img) => sum + img.file.size * img.upload.progress, 0)
  return loaded / total
}

export async function sha256(file: File) {
  const digest = await crypto.subtle.digest('SHA-256', await file.arrayBuffer())
  return Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, '0'))
    .join('')
}

export type Platform = 'ios' | 'android' | 'desktop'

export function detectPlatform(): Platform {
  if (typeof navigator === 'undefined') return 'desktop'
  const ua = navigator.userAgent
  if (/iPad|iPhone|iPod/.test(ua) || (ua.includes('Macintosh') && navigator.maxTouchPoints > 1)) return 'ios'
  if (/Android/i.test(ua)) return 'android'
  return 'desktop'
}

export function isTouchDevice() {
  return typeof window !== 'undefined' && window.matchMedia('(pointer: coarse)').matches
}
