import type { CompanyProfile, CostCalculation, Draft, ExportFormat, ExportMode, ExtractResponse, Health, Language } from '../types'
import { FIELD_LABEL, FIELD_SPECS } from './fields'

export class ApiError extends Error {
  status: number
  /** Individual problems (e.g. one per invalid field for a 422); empty when there is just one message. */
  details: string[]
  constructor(message: string, status: number, details: string[] = []) {
    super(message)
    this.status = status
    this.details = details
  }
}

/** `?mock=1` in the URL switches to an in-browser fake backend (dev / visual testing only). */
export const MOCK_MODE = typeof window !== 'undefined' && new URLSearchParams(window.location.search).has('mock')

type ValidationItem = { loc?: unknown[]; msg?: string }

/** Turns FastAPI's `detail` list into readable sentences ("Value error, A; B" -> ["A", "B"]). */
export function validationMessages(detail: ValidationItem[]): string[] {
  const out: string[] = []
  const perField = new Map<string, number>()
  for (const d of detail) {
    const k = (d.loc ?? []).find((l): l is string => typeof l === 'string' && l in FIELD_SPECS)
    if (k) perField.set(k, (perField.get(k) ?? 0) + 1)
  }
  const push = (text: string) => {
    const sentence = text.charAt(0).toUpperCase() + text.slice(1)
    if (!out.includes(sentence)) out.push(sentence)
  }
  for (const d of detail) {
    const msg = String(d.msg ?? '').replace(/^Value error,\s*/i, '').trim()
    if (!msg) continue
    const fieldKey = (d.loc ?? []).find((l): l is string => typeof l === 'string' && l in FIELD_SPECS)
    if (fieldKey) {
      const label = FIELD_LABEL(fieldKey)
      // A union type (str | int | float | bool) yields one error per member: collapse them.
      if ((perField.get(fieldKey) ?? 0) > 1) push(`${label}: invalid value`)
      else push(msg.includes(label) ? msg : `${label}: ${msg}`)
      continue
    }
    // The profile's model validator reports all problems in one message, joined with "; ".
    for (const part of msg.split(/;\s+/)) if (part.trim()) push(part.trim())
  }
  return out
}

async function errorFrom(res: Response): Promise<ApiError> {
  let message = `${res.status} ${res.statusText}`.trim()
  let details: string[] = []
  let hasDetail = false
  try {
    const body = await res.json()
    hasDetail = body?.detail !== undefined
    if (typeof body?.detail === 'string') message = body.detail
    else if (Array.isArray(body?.detail)) {
      details = validationMessages(body.detail)
      message = details.length === 1 ? details[0] : `${details.length} inputs are invalid`
      if (details.length <= 1) details = []
    }
  } catch {
    /* not JSON */
  }
  // A 502/504 without a FastAPI body comes from the Vite proxy: the backend is down.
  if (!hasDetail && (res.status === 502 || res.status === 504)) message = 'Backend not reachable. Is the API server running on port 8000?'
  return new ApiError(message, res.status, details)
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
  exportDraft(draft: Draft, format: ExportFormat, mode: ExportMode): Promise<{ blob: Blob; filename: string }>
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
  async exportDraft(draft, format, mode) {
    const res = await request(`/api/export/${format}?mode=${mode}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(draft),
    })
    const blob = await res.blob()
    const safe = (draft.profile.company_name?.value ? String(draft.profile.company_name.value) : 'draft')
      .replace(/[^\w-]+/g, '_')
      .slice(0, 40)
    return { blob, filename: filenameFrom(res, `FZulG_draft_${safe}_${mode}.${format}`) }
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
  exportDraft: (d, f, m) => getApi().then((a) => a.exportDraft(d, f, m)),
}

export const errorMessage = (e: unknown) =>
  e instanceof Error ? e.message : typeof e === 'string' ? e : 'Something went wrong.'

/** All problems of an error as separate lines (validation errors list each invalid input). */
export const errorDetails = (e: unknown): string[] => (e instanceof ApiError && e.details.length ? e.details : [errorMessage(e)])
