import type { FirebaseOptions } from 'firebase/app'
import { lazy, Suspense, useEffect, useState } from 'react'
import App from '../App'

const ReviewerSignIn = lazy(() => import('./ReviewerSignIn'))

function AccessMessage({ children }: { children: string }) {
  return <main className="mx-auto max-w-md px-4 py-16 text-sm text-zinc-700" role="status">{children}</main>
}

export function ReviewerAccess() {
  const [config, setConfig] = useState<FirebaseOptions | null | undefined>(undefined)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    void fetch('/auth/config', { signal: controller.signal }).then(async (response) => {
      if (!response.ok) throw new Error('Sign-in configuration unavailable.')
      const result: { firebase: FirebaseOptions | null } = await response.json()
      setConfig(result.firebase)
    }).catch(() => {
      if (!controller.signal.aborted) setFailed(true)
    })
    return () => controller.abort()
  }, [])

  if (failed) return <AccessMessage>Could not reach the app. Reload to try again.</AccessMessage>
  if (config === undefined) return <AccessMessage>Loading…</AccessMessage>
  if (config === null) return <App />
  return (
    <Suspense fallback={<AccessMessage>Loading sign-in…</AccessMessage>}>
      <ReviewerSignIn config={config} />
    </Suspense>
  )
}
