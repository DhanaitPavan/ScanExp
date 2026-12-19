'use client'

import useSWR from 'swr'
import { isApiConfigured } from '@/lib/api/client'
import { getIngredient, getReport, getScan, listMyScans } from '@/lib/api/services'
import {
  getSampleIngredient,
  getSampleReport,
  getSampleScanDetail,
  sampleProfile,
  sampleScans,
} from '@/lib/sample-data'

/** True when the UI is rendering labelled sample data instead of the backend. */
export const isSampleMode = !isApiConfigured

export function useScans() {
  return useSWR(['scans'], async () => {
    if (isSampleMode) return sampleScans
    const page = await listMyScans({ limit: 50 })
    return page.items
  })
}

export function useScan(scanId: string) {
  return useSWR(['scan', scanId], () => (isSampleMode ? getSampleScanDetail(scanId) : getScan(scanId)))
}

export function useReport(scanId: string) {
  return useSWR(['report', scanId], () => (isSampleMode ? getSampleReport(scanId) : getReport(scanId)))
}

export function useIngredient(canonicalId: string) {
  return useSWR(['ingredient', canonicalId], async () => {
    if (isSampleMode) return getSampleIngredient(canonicalId)
    return getIngredient(canonicalId)
  })
}

export function useProfile() {
  return useSWR(['profile'], async () => sampleProfile)
}
