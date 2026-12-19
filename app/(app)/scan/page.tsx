import type { Metadata } from 'next'
import { NewScanView } from '@/components/scan/new-scan-view'

export const metadata: Metadata = { title: 'New scan' }

export default function ScanPage() {
  return <NewScanView />
}
