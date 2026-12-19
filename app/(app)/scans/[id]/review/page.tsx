import type { Metadata } from 'next'
import { ReviewView } from '@/components/review/review-view'

export const metadata: Metadata = { title: 'Review scan' }

export default async function ReviewPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  return <ReviewView scanId={id} />
}
