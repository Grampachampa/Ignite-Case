import type { CompanyProfile, Draft, ExportMode, Language } from '../types'
import { normalizeProfile } from './fields'

export type Screen = 'start' | 'form' | 'draft'

export interface WorkingState {
  screen: Screen
  profile: CompanyProfile
  language: Language
  currentDraftId: string | null
}

export interface StoredDraft {
  draft: Draft
  edited: boolean
  updated_at: string
}

const WORKING_KEY = 'fzulg.working.v1'
const DRAFTS_KEY = 'fzulg.drafts.v1'

export type StorageResult = { ok: true } | { ok: false; quota: boolean; message: string }

function isQuotaError(e: unknown) {
  return (
    e instanceof DOMException &&
    (e.name === 'QuotaExceededError' || e.name === 'NS_ERROR_DOM_QUOTA_REACHED' || e.code === 22 || e.code === 1014)
  )
}

function write(key: string, value: unknown): StorageResult {
  try {
    localStorage.setItem(key, JSON.stringify(value))
    return { ok: true }
  } catch (e) {
    const quota = isQuotaError(e)
    return {
      ok: false,
      quota,
      message: quota
        ? 'Browser storage is full. Delete old drafts from the history to keep saving.'
        : 'Could not save to browser storage (it may be disabled).',
    }
  }
}

function read<T>(key: string): T | null {
  try {
    const raw = localStorage.getItem(key)
    return raw ? (JSON.parse(raw) as T) : null
  } catch {
    return null
  }
}

export function loadWorking(): WorkingState | null {
  const w = read<Partial<WorkingState>>(WORKING_KEY)
  if (!w || typeof w !== 'object') return null
  return {
    screen: w.screen === 'form' || w.screen === 'draft' ? w.screen : 'start',
    profile: normalizeProfile(w.profile),
    language: w.language === 'de' ? 'de' : 'en',
    currentDraftId: typeof w.currentDraftId === 'string' ? w.currentDraftId : null,
  }
}

export const saveWorking = (w: WorkingState) => write(WORKING_KEY, w)

export function clearWorking() {
  try {
    localStorage.removeItem(WORKING_KEY)
  } catch {
    /* ignore */
  }
}

export function loadDrafts(): StoredDraft[] {
  const list = read<StoredDraft[]>(DRAFTS_KEY)
  if (!Array.isArray(list)) return []
  return list
    .filter((d) => d && d.draft && typeof d.draft.id === 'string')
    .map((d) => ({ ...d, draft: normalizeDraft(d.draft) }))
}

/** Fills fields that drafts stored by older versions (or a partial API response) may lack. */
export function normalizeDraft(d: Draft): Draft {
  const kind = d.kind === 'assessment' ? 'assessment' : 'claim'
  return {
    ...d,
    kind,
    language: d.language === 'de' ? 'de' : 'en',
    profile: normalizeProfile(d.profile, d.created_at),
    technical_uncertainty: d.technical_uncertainty ?? null,
    rd_activities: d.rd_activities ? { ...d.rd_activities, items: d.rd_activities.items ?? [] } : null,
    calculation: d.calculation
      ? {
          ...d.calculation,
          estimated_inputs: d.calculation.estimated_inputs ?? [],
          scenario: d.calculation.scenario ?? null,
          // Drafts stored before claim-year checks: no status was computed, so don't flag anything.
          claim_year_status: d.calculation.claim_year_status ?? 'ok',
          claim_year_message: d.calculation.claim_year_message ?? null,
          claim_year_min: d.calculation.claim_year_min ?? 2020,
          claim_year_max: d.calculation.claim_year_max ?? new Date().getFullYear(),
        }
      : null,
    assessment: d.assessment ? { ...d.assessment, what_would_change: d.assessment.what_would_change ?? [] } : null,
    notes: d.notes ?? [],
  }
}

const DOC_MODE_KEY = 'fzulg.docMode.v1'

export function loadDocMode(): ExportMode {
  try {
    return localStorage.getItem(DOC_MODE_KEY) === 'clean' ? 'clean' : 'review'
  } catch {
    return 'review'
  }
}

export function saveDocMode(mode: ExportMode) {
  try {
    localStorage.setItem(DOC_MODE_KEY, mode)
  } catch {
    /* per-browser convenience only */
  }
}

export const saveDrafts = (list: StoredDraft[]) => write(DRAFTS_KEY, list)
