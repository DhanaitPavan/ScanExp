'use client'

import useSWR from 'swr'
import type { Category, Paginated, ScanSummary, UserStats } from '@/lib/api/types'
import {
  getAuthMe,
  getIngredient,
  getMyProfile,
  getMyStats,
  getReport,
  getScan,
  getScanChat,
  listMyScans,
  listScanQuestions,
} from '@/lib/api/services'

export function useScans(params: { limit?: number; q?: string; category?: Category } = {}) {
  const key = ['scans', params.limit ?? 50, params.q ?? '', params.category ?? 'all'] as const
  return useSWR<ScanSummary[]>(key, async () => {
    const page = await listMyScans({
      limit: params.limit ?? 50,
      q: params.q?.trim() || undefined,
      category: params.category,
    })
    return page.items
  })
}

export function useScansPage(params: { limit?: number; cursor?: string; q?: string; category?: Category } = {}) {
  const key = ['scans-page', params.limit ?? 20, params.cursor ?? '', params.q ?? '', params.category ?? 'all'] as const
  return useSWR<Paginated<ScanSummary>>(key, async () => {
    return listMyScans({
      limit: params.limit ?? 20,
      cursor: params.cursor,
      q: params.q?.trim() || undefined,
      category: params.category,
    })
  })
}

export function useScan(scanId: string) {
  return useSWR(['scan', scanId], () => getScan(scanId))
}

export function useScanChat(scanId: string) {
  return useSWR(['scan-chat', scanId], () => getScanChat(scanId))
}

export function useReport(scanId: string) {
  return useSWR(['report', scanId], () => getReport(scanId))
}

export function useScanQuestions(scanId: string) {
  return useSWR(['scan-questions', scanId], async () => {
    const res = await listScanQuestions(scanId)
    return res.items
  })
}

export function useIngredient(canonicalId: string) {
  return useSWR(['ingredient', canonicalId], () => getIngredient(canonicalId))
}

export function useAuthMe() {
  return useSWR(['auth-me'], () => getAuthMe())
}

export function useProfile() {
  return useSWR(['profile'], () => getMyProfile())
}

export function useStats() {
  return useSWR<UserStats>(['stats'], () => getMyStats())
}
