import { initializeApp, type FirebaseOptions } from 'firebase/app'
import {
  getAuth, isSignInWithEmailLink, onAuthStateChanged, sendSignInLinkToEmail,
  signInWithEmailLink, signOut, type User,
} from 'firebase/auth'
import { useEffect, useState, type FormEvent } from 'react'
import App from '../App'
import { setTokenProvider } from '../lib/api'
import { Button } from './ui/button'
import { Card } from './ui/card'

const EMAIL_HINT = 'fzulg.signInEmail'

function emailHint() {
  try {
    return localStorage.getItem(EMAIL_HINT) ?? ''
  } catch {
    return ''
  }
}

function rememberEmail(email?: string) {
  try {
    if (email) localStorage.setItem(EMAIL_HINT, email)
    else localStorage.removeItem(EMAIL_HINT)
  } catch {
    // The reviewer can enter the address manually if browser storage is unavailable.
  }
}

export default function ReviewerSignIn({ config }: { config: FirebaseOptions }) {
  const [auth] = useState(() => getAuth(initializeApp(config, 'reviewer')))

  const [session, setSession] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)
  const [email, setEmail] = useState(emailHint)
  const [link, setLink] = useState(() => isSignInWithEmailLink(auth, window.location.href))
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    const stop = onAuthStateChanged(auth, async (user) => {
      if (!user) {
        setTokenProvider(null)
        setSession(null)
        setLoading(false)
        return
      }

      try {
        const token = await user.getIdToken()
        const response = await fetch('/api/health', { headers: { Authorization: `Bearer ${token}` } })
        if (!active || auth.currentUser?.uid !== user.uid) return
        if (!response.ok) {
          setError(response.status === 403 ? 'This email address does not have access.' : 'Could not verify your sign-in. Try again.')
          await signOut(auth)
          return
        }
        setTokenProvider(() => user.getIdToken())
        setError('')
        setSession(user)
      } catch {
        if (active) setError('Could not verify your sign-in. Try again.')
      } finally {
        if (active) setLoading(false)
      }
    })
    return () => {
      active = false
      stop()
      setTokenProvider(null)
    }
  }, [auth])

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    setStatus('')
    const address = email.trim()
    try {
      if (link) {
        await signInWithEmailLink(auth, address, window.location.href)
        rememberEmail()
        window.history.replaceState(null, '', '/')
        setLink(false)
      } else {
        await sendSignInLinkToEmail(auth, address, { url: `${window.location.origin}/`, handleCodeInApp: true })
        rememberEmail(address)
        setStatus('Check your email for the sign-in link.')
      }
    } catch {
      setError(link ? 'Could not use that link. Check the email address or request a new link.' : 'Could not send the link. Try again.')
    } finally {
      setBusy(false)
    }
  }

  if (loading) return <AccessMessage>Checking sign-in…</AccessMessage>
  if (session) return <App key={session.uid} reviewerId={session.uid} onSignOut={() => { void signOut(auth) }} />

  return (
    <main className="mx-auto max-w-md px-4 py-16">
      <Card className="p-6 sm:p-8">
        <h1 className="text-xl font-semibold text-zinc-900">FZulG Draft Assistant</h1>
        <form className="mt-6 space-y-4" onSubmit={(event) => void submit(event)}>
          <label className="block text-sm font-medium">
            Invited email address
            <input type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)}
              className="mt-2 block w-full rounded-lg border border-zinc-300 px-3 py-2 font-normal focus-visible:outline-2 focus-visible:outline-brand-500" />
          </label>
          {status && <p role="status" className="text-sm text-zinc-700">{status}</p>}
          {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
          <div className="flex flex-wrap gap-2">
            <Button type="submit" variant="primary" loading={busy}>{link ? 'Sign in' : 'Send sign-in link'}</Button>
            {link && <Button variant="ghost" disabled={busy} onClick={() => {
              window.history.replaceState(null, '', '/')
              setLink(false)
              setError('')
            }}>Request new link</Button>}
          </div>
        </form>
      </Card>
    </main>
  )
}

function AccessMessage({ children }: { children: string }) {
  return <main className="mx-auto max-w-md px-4 py-16 text-sm text-zinc-700" role="status">{children}</main>
}
