import { apiRequest, buildUrl, newIdempotencyKey, setSessionToken } from './client'
import type {
  AuthSessionInfo,
  Category,
  CategoryMeta,
  EvidenceGradeMeta,
  FollowUpItem,
  IngredientDetail,
  OcrProcessResult,
  Paginated,
  ParsedIngredient,
  ParsedIngredientsResult,
  Reference,
  RegionType,
  Report,
  ScanChatResult,
  ScanDetail,
  ScanEvent,
  ScanSummary,
  TextRegion,
  UserProfile,
  UserStats,
} from './types'

/* Scan lifecycle — mirrors section 7 of the ScanExp blueprint. */

export function createScan(input: { category?: Category; locale?: string }) {
  return apiRequest<{ scanId: string; status: 'created'; uploadLimits: { maxImages: number; maxBytes: number } }>(
    '/v1/scans',
    { method: 'POST', body: input, idempotencyKey: newIdempotencyKey() },
  )
}

export function registerScanImages(
  scanId: string,
  images: { filename: string; contentType: string; size: number; sha256: string }[],
) {
  return apiRequest<{ images: { imageId: string; uploadUrl: string; expiry: string }[] }>(
    `/v1/scans/${encodeURIComponent(scanId)}/images`,
    { method: 'POST', body: { images } },
  )
}

/** Uploads go straight to object storage via the presigned URL, never through the web tier. */
export function uploadToPresignedUrl(
  uploadUrl: string,
  file: Blob,
  options: { onProgress?: (fraction: number) => void; signal?: AbortSignal } = {},
) {
  // XHR rather than fetch: fetch cannot report upload progress in browsers.
  return new Promise<void>((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('PUT', uploadUrl)
    if (file.type) xhr.setRequestHeader('Content-Type', file.type)
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) options.onProgress?.(event.loaded / event.total)
    }
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        options.onProgress?.(1)
        resolve()
      } else {
        reject(new Error(`Upload failed with status ${xhr.status}`))
      }
    }
    xhr.onerror = () => reject(new Error('Network error while uploading'))
    xhr.onabort = () => reject(new DOMException('Upload cancelled', 'AbortError'))
    options.signal?.addEventListener('abort', () => xhr.abort(), { once: true })
    xhr.send(file)
  })
}

export function completeImageUpload(scanId: string, imageId: string) {
  return apiRequest<{ status: 'processing' | 'needs_input'; imageId: string; verifiedSha256: string }>(
    `/v1/scans/${encodeURIComponent(scanId)}/images/${encodeURIComponent(imageId)}/complete`,
    { method: 'POST', idempotencyKey: newIdempotencyKey() },
  )
}

export function processScanOcr(scanId: string) {
  return apiRequest<OcrProcessResult>(
    `/v1/scans/${encodeURIComponent(scanId)}/ocr`,
    { method: 'POST' },
  )
}

export function getScanRegions(scanId: string) {
  return apiRequest<{ regions: TextRegion[] }>(
    `/v1/scans/${encodeURIComponent(scanId)}/regions`,
  )
}

export function getScanImagePreviewUrl(scanId: string, imageId: string) {
  return buildUrl(`/v1/scans/${encodeURIComponent(scanId)}/images/${encodeURIComponent(imageId)}/preview`)
}

export function submitManualText(scanId: string, text: string, regionType: RegionType) {
  return apiRequest<{ regions: TextRegion[] }>(`/v1/scans/${encodeURIComponent(scanId)}/text`, {
    method: 'POST',
    body: { text, regionType },
  })
}

export function getScan(scanId: string) {
  return apiRequest<ScanDetail>(`/v1/scans/${encodeURIComponent(scanId)}`)
}

/** Opens the SSE progress stream using HttpOnly cookie credentials. Returns a cleanup function. */
export function subscribeToScanEvents(
  scanId: string,
  onEvent: (event: ScanEvent) => void,
  onError?: () => void,
) {
  const source = new EventSource(buildUrl(`/v1/scans/${encodeURIComponent(scanId)}/events`), {
    withCredentials: true,
  })
  let closed = false
  const close = () => {
    if (closed) return
    closed = true
    source.close()
  }
  const types: ScanEvent['type'][] = ['stage', 'partial', 'needs_input', 'done', 'error']
  for (const type of types) {
    source.addEventListener(type, (message) => {
      const data = (message as MessageEvent<string>).data
      // Native EventSource transport errors also fire an 'error' Event with undefined data;
      // ignore those here so transient SSE drops do not abort active HTTP requests.
      if (typeof data !== 'string' || !data) return
      let parsed: unknown = data
      try {
        parsed = JSON.parse(data)
      } catch {
        // Plain-text payload.
      }
      onEvent({ type, ...(typeof parsed === 'object' && parsed ? parsed : { data: parsed }) } as ScanEvent)
    })
  }
  source.onerror = () => {
    // Allow browser auto-reconnect for transient drops; notify caller if permanently closed.
    if (source.readyState === EventSource.CLOSED) {
      onError?.()
      close()
    }
  }
  return close
}

export function updateScanCategory(scanId: string, category: Category) {
  return apiRequest<ScanDetail>(`/v1/scans/${encodeURIComponent(scanId)}/category`, {
    method: 'PATCH',
    body: { category },
  })
}

export function updateRegionText(scanId: string, regionId: string, text: string) {
  return apiRequest<TextRegion>(
    `/v1/scans/${encodeURIComponent(scanId)}/regions/${encodeURIComponent(regionId)}`,
    { method: 'PATCH', body: { text } },
  )
}

export function deleteRegion(scanId: string, regionId: string) {
  return apiRequest<void>(
    `/v1/scans/${encodeURIComponent(scanId)}/regions/${encodeURIComponent(regionId)}`,
    { method: 'DELETE' },
  )
}

export function identifyScanIngredients(scanId: string) {
  return apiRequest<
    ParsedIngredientsResult & {
      scanId: string
      category: Category
      categorySource: 'auto' | 'user'
      resolvedCount: number
      unresolvedCount: number
    }
  >(`/v1/scans/${encodeURIComponent(scanId)}/identify`, { method: 'POST' })
}

export function getScanIngredients(scanId: string) {
  return apiRequest<ParsedIngredientsResult>(`/v1/scans/${encodeURIComponent(scanId)}/ingredients`)
}

export function confirmScanIngredients(
  scanId: string,
  confirmations: { itemId: string; canonicalId?: string; status?: 'unknown' }[],
) {
  return apiRequest<ParsedIngredientsResult>(
    `/v1/scans/${encodeURIComponent(scanId)}/ingredients/confirmation`,
    { method: 'PUT', body: { items: confirmations } },
  )
}

export function startAnalysis(scanId: string, depth: 'summary' | 'full' = 'full') {
  return apiRequest<{
    runId: string
    status: 'queued' | 'processing' | 'complete' | 'failed' | 'not_implemented'
    detail?: string | null
  }>(`/v1/scans/${encodeURIComponent(scanId)}/analyze`, {
    method: 'POST',
    body: { depth },
    idempotencyKey: newIdempotencyKey(),
  })
}

export function getReport(scanId: string) {
  return apiRequest<Report>(`/v1/scans/${encodeURIComponent(scanId)}/report`, { query: { format: 'json' } })
}

export function getReportPdf(scanId: string) {
  return apiRequest<Blob>(`/v1/scans/${encodeURIComponent(scanId)}/report.pdf`)
}

export function listScanQuestions(scanId: string) {
  return apiRequest<{ items: FollowUpItem[] }>(`/v1/scans/${encodeURIComponent(scanId)}/questions`)
}

export function getScanChat(scanId: string) {
  return apiRequest<ScanChatResult>(`/v1/scans/${encodeURIComponent(scanId)}/chat`)
}

export function sendScanChat(scanId: string, message?: string) {
  return apiRequest<ScanChatResult>(`/v1/scans/${encodeURIComponent(scanId)}/chat`, {
    method: 'POST',
    body: { message: message ?? null },
  })
}

export function askFollowUpQuestion(scanId: string, question: string) {
  return apiRequest<FollowUpItem>(
    `/v1/scans/${encodeURIComponent(scanId)}/questions`,
    { method: 'POST', body: { question } },
  )
}

export function deleteScan(scanId: string) {
  return apiRequest<void>(`/v1/scans/${encodeURIComponent(scanId)}`, { method: 'DELETE' })
}

/* Knowledge and reference */

export function searchIngredients(q: string, category?: Category) {
  return apiRequest<{ items: { canonicalId: string; name: string; synonyms: string[] }[] }>(
    '/v1/ingredients/search',
    { query: { q, category } },
  )
}

export function getIngredient(canonicalId: string) {
  return apiRequest<IngredientDetail>(`/v1/ingredients/${encodeURIComponent(canonicalId)}`)
}

export function getReference(chunkId: string) {
  return apiRequest<Reference>(`/v1/references/${encodeURIComponent(chunkId)}`)
}

export function getCategories() {
  return apiRequest<{ items: CategoryMeta[] }>('/v1/meta/categories')
}

export function getEvidenceGrades() {
  return apiRequest<{ items: EvidenceGradeMeta[] }>('/v1/meta/evidence-grades')
}

/* Account and privacy */

export async function createAnonymousSession() {
  const session = await apiRequest<{ token: string; expiresAt: string; userId: string; isAnonymous: boolean }>(
    '/v1/auth/session',
    { method: 'POST' },
  )
  setSessionToken(session.token)
  return session
}

export async function registerAccount(input: { displayName: string; email: string; password: string }) {
  const session = await apiRequest<{ token: string; expiresAt: string; userId: string; isAnonymous: boolean }>(
    '/v1/auth/register',
    { method: 'POST', body: input },
  )
  setSessionToken(session.token)
  return session
}

export async function loginAccount(input: { email: string; password: string }) {
  const session = await apiRequest<{ token: string; expiresAt: string; userId: string; isAnonymous: boolean }>(
    '/v1/auth/login',
    { method: 'POST', body: input },
  )
  setSessionToken(session.token)
  return session
}

export function getAuthMe() {
  return apiRequest<AuthSessionInfo>('/v1/auth/me')
}

export async function revokeSession() {
  await apiRequest<void>('/v1/auth/session', { method: 'DELETE' })
  setSessionToken(null)
}

export function listMyScans(params: { limit?: number; cursor?: string; q?: string; category?: Category } = {}) {
  return apiRequest<Paginated<ScanSummary>>('/v1/me/scans', { query: params })
}

export function getMyStats() {
  return apiRequest<UserStats>('/v1/me/stats')
}

export function getMyProfile() {
  return apiRequest<UserProfile>('/v1/me/profile')
}

export function updateProfile(profile: Partial<UserProfile>) {
  return apiRequest<UserProfile>('/v1/me/profile', { method: 'PUT', body: profile })
}

export async function deleteAccount() {
  await apiRequest<void>('/v1/me', { method: 'DELETE' })
  setSessionToken(null)
}

export function exportMyData() {
  return apiRequest<Blob>('/v1/me/export')
}

export function sendFeedback(input: { scanId: string; claimId?: string; message: string }) {
  return apiRequest<{ id: string }>('/v1/feedback', { method: 'POST', body: input })
}
