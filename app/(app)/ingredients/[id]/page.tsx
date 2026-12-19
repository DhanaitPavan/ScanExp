import type { Metadata } from 'next'
import { IngredientView } from '@/components/ingredient/ingredient-view'

export const metadata: Metadata = { title: 'Ingredient' }

export default async function IngredientPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  return <IngredientView canonicalId={id} />
}
