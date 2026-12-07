import type { CompanyProfile, CostCalculation, Draft, ExtractResponse, Health, Language } from '../types'

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

/** `?mock=1` in the URL switches to an in-browser fake backend (dev / visual testing only). */
export const MOCK_MODE = typeof window !== 'undefined' && new URLSearchParams(window.location.search).has('mock')

async function errorFrom(res: Response): Promise<ApiError> {
  let message = `${res.status} ${res.statusText}`.trim()
  let hasDetail = false
  try {
    const body = await res.json()
    hasDetail = body?.detail !== undefined
    if (typeof body?.detail === 'string') message = body.detail
    else if (Array.isArray(body?.detail)) {
      // FastAPI validation errors
      message = body.detail
        .map((d: { loc?: unknown[]; msg?: string }) => `${(d.loc ?? []).slice(1).join('.')}: ${d.msg ?? ''}`)
        .join('; ')
    }
  } catch {
    /* not JSON */
  }
  // A 502/504 without a FastAPI body comes from the Vite proxy: the backend is down.
  if (!hasDetail && (res.status === 502 || res.status === 504)) message = 'Backend not reachable. Is the API server running on port 8000?'
  return new ApiError(message, res.status)
}

async function request(path: string, init?: RequestInit): Promise<Response> {
  let res: Response
  try {
    res = await fetch(path, init)
  } catch {
    throw new ApiError('Network error: could not reach the backend.', 0)
  }
  if (!res.ok) throw await errorFrom(res)
  return res
}

async function postJson<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  const res = await request(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })
  return res.json() as Promise<T>
}

function filenameFrom(res: Response, fallback: string): string {
  const cd = res.headers.get('Content-Disposition') ?? ''
  const star = /filename\*\s*=\s*(?:UTF-8'')?([^;]+)/i.exec(cd)
  if (star) {
    try {
      return decodeURIComponent(star[1].trim().replace(/^"|"$/g, ''))
    } catch {
      /* fall through */
    }
  }
  const plain = /filename\s*=\s*"?([^";]+)"?/i.exec(cd)
  return plain ? plain[1].trim() : fallback
}

export function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export interface Api {
  health(): Promise<Health>
  extract(input: { files: File[]; text?: string; profile?: CompanyProfile }): Promise<ExtractResponse>
  estimate(profile: CompanyProfile): Promise<ExtractResponse>
  calculate(profile: CompanyProfile, signal?: AbortSignal): Promise<CostCalculation>
  draft(profile: CompanyProfile, language: Language): Promise<Draft>
  exportDraft(draft: Draft, format: 'pdf' | 'docx'): Promise<{ blob: Blob; filename: string }>
}

export const realApi: Api = {
  async health() {
    const res = await request('/api/health')
    return res.json()
  },
  async extract({ files, text, profile }) {
    const fd = new FormData()
    for (const f of files) fd.append('files', f, f.name)
    if (text && text.trim()) fd.append('text', text)
    if (profile) fd.append('profile', JSON.stringify(profile))
    const res = await request('/api/extract', { method: 'POST', body: fd })
    return res.json()
  },
  estimate: (profile) => postJson('/api/estimate', { profile }),
  calculate: (profile, signal) => postJson('/api/calculate', { profile }, signal),
  draft: (profile, language) => postJson('/api/draft', { profile, language }),
  async exportDraft(draft, format) {
    const res = await request(`/api/export/${format}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(draft),
    })
    const blob = await res.blob()
    const safe = (draft.profile.company_name?.value ? String(draft.profile.company_name.value) : 'draft')
      .replace(/[^\w-]+/g, '_')
      .slice(0, 40)
    return { blob, filename: filenameFrom(res, `FZulG_draft_${safe}.${format}`) }
  },
}

let apiPromise: Promise<Api> | null = null

/** Resolves the API implementation (the mock is code-split and only loaded with ?mock=1). */
export function getApi(): Promise<Api> {
  if (!apiPromise) {
    apiPromise = MOCK_MODE ? import('./mock').then((m) => m.mockApi) : Promise.resolve(realApi)
  }
  return apiPromise
}

export const api: Api = {
  health: () => getApi().then((a) => a.health()),
  extract: (i) => getApi().then((a) => a.extract(i)),
  estimate: (p) => getApi().then((a) => a.estimate(p)),
  calculate: (p, s) => getApi().then((a) => a.calculate(p, s)),
  draft: (p, l) => getApi().then((a) => a.draft(p, l)),
  exportDraft: (d, f) => getApi().then((a) => a.exportDraft(d, f)),
}

export const errorMessage = (e: unknown) =>
  e instanceof Error ? e.message : typeof e === 'string' ? e : 'Something went wrong.'
