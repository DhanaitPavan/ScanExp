import { Suspense } from 'react'
import { AuthView } from '@/components/auth/auth-view'

export default function AuthPage() {
  return (
    <Suspense fallback={<div className="min-h-dvh bg-background" />}>
      <AuthView />
    </Suspense>
  )
}
