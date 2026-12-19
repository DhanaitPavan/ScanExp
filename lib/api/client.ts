import type { ProblemDetail } from './types'

const RAW_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? ''

export const API_BASE_URL = RAW_BASE_URL.replace(/\/+$/, '')

export const isApiConfigured = API_BASE_URL.length > 0

// Session tokens are held in memory only; the blueprint forbids health data in local storage.
let sessionToken: string | null = null

export function setSessionToken(token: string | null) {
  sessionToken = token
}

export function getSessionToken() {
  return sessionToken
}

export class ApiError extends Error {
  readonly status: number
  readonly code?: string
  readonly problem: ProblemDetail

  constructor(problem: ProblemDetail) {
    super(problem.detail ?? problem.title)
    this.name = 'ApiError'
    this.status = problem.status
    this.code = problem.code
    this.problem = problem
  }
}

type RequestOptions = Omit<RequestInit, 'body'> & {
  body?: unknown
  idempotencyKey?: string
  query?: Record<string, string | number | undefined>
}

export function buildUrl(path: string, query?: RequestOptions['query']) {
  if (!isApiConfigured) {
    throw new ApiError({
      title: 'API not configured',
      status: 0,
      code: 'api_not_configured',
      detail: 'Set NEXT_PUBLIC_API_BASE_URL to connect ScanExp to its backend.',
    })
  }
  const url = new URL(`${API_BASE_URL}${path}`)
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== '') url.searchParams.set(key, String(value))
    }
  }
  return url.toString()
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { body, idempotencyKey, query, headers, ...init } = options
  const requestHeaders = new Headers(headers)
  requestHeaders.set('Accept', 'application/json')
  if (body !== undefined && !(body instanceof FormData)) {
    requestHeaders.set('Content-Type', 'application/json')
  }
  if (sessionToken) requestHeaders.set('Authorization', `Bearer ${sessionToken}`)
  if (idempotencyKey) requestHeaders.set('Idempotency-Key', idempotencyKey)

  const response = await fetch(buildUrl(path, query), {
    ...init,
    headers: requestHeaders,
    body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
  })

  if (!response.ok) {
    let problem: ProblemDetail = { title: response.statusText || 'Request failed', status: response.status }
    try {
      const parsed = (await response.json()) as Partial<ProblemDetail>
      problem = { ...problem, ...parsed, status: response.status }
    } catch {
      // Non-JSON error body; keep the status-based problem.
    }
    throw new ApiError(problem)
  }

  if (response.status === 204) return undefined as T
  const contentType = response.headers.get('Content-Type') ?? ''
  if (contentType.includes('application/json')) return (await response.json()) as T
  return (await response.blob()) as T
}

export function newIdempotencyKey() {
  return crypto.randomUUID()
}
