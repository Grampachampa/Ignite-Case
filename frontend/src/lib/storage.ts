import type { CompanyProfile, Draft, ExportMode, Language } from '../types'
import { claimYearWindow, emptyProfile, hasAnyValue, normalizeProfile, sameProfile } from './fields'

export interface StoredDraft {
  draft: Draft
  edited: boolean
  updated_at: string
}

export interface Enquiry {
  id: string
  profile: CompanyProfile
  language: Language
  updated_at: string
  drafts: StoredDraft[]
}

export type View =
  | { screen: 'start' | 'queue' }
  | { screen: 'form'; enquiryId: string }
  | { screen: 'draft'; enquiryId: string; draftId: string }

export interface WorkspaceState {
  enquiries: Enquiry[]
  view: View
}

const WORKSPACE_KEY = 'fzulg.workspace.v2'
const LEGACY_WORKING_KEY = 'fzulg.working.v1'
const LEGACY_DRAFTS_KEY = 'fzulg.drafts.v1'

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

export function newEnquiry(profile = emptyProfile(), language: Language = 'en'): Enquiry {
  return { id: crypto.randomUUID(), profile, language, updated_at: new Date().toISOString(), drafts: [] }
}

function normalizeDrafts(list: StoredDraft[] | null): StoredDraft[] {
  if (!Array.isArray(list)) return []
  return list
    .filter((d) => d && d.draft && typeof d.draft.id === 'string')
    .map((d) => ({ ...d, draft: normalizeDraft(d.draft) }))
}

function migrateWorkspace(): WorkspaceState {
  const working = read<{ screen?: string; profile?: CompanyProfile; language?: Language; currentDraftId?: string }>(LEGACY_WORKING_KEY)
  const drafts = normalizeDrafts(read<StoredDraft[]>(LEGACY_DRAFTS_KEY))
  const profile = normalizeProfile(working?.profile)
  const language = working?.language === 'de' ? 'de' : 'en'
  const intake = working?.screen === 'form' || hasAnyValue(profile) ? newEnquiry(profile, language) : null
  const enquiries = intake ? [intake] : []
  let selected: View | null = null

  // Legacy drafts have no case ID. Merge only versions that share the same inputs and language.
  for (const stored of drafts) {
    const { draft, updated_at } = stored
    let enquiry = enquiries.find((e) => e.language === draft.language && sameProfile(e.profile, draft.profile))
    if (!enquiry) {
      enquiry = newEnquiry(draft.profile, draft.language)
      enquiry.updated_at = updated_at || draft.created_at
      enquiries.push(enquiry)
    }
    enquiry.drafts.push(stored)
    if (updated_at > enquiry.updated_at) enquiry.updated_at = updated_at
    if (draft.id === working?.currentDraftId) selected = { screen: 'draft', enquiryId: enquiry.id, draftId: draft.id }
  }

  let view: View = { screen: enquiries.length ? 'queue' : 'start' }
  if (working?.screen === 'draft' && selected) view = selected
  else if (intake) view = { screen: 'form', enquiryId: intake.id }
  return { enquiries, view }
}

export function loadWorkspace(reviewerId?: string): WorkspaceState {
  const saved = read<WorkspaceState>(reviewerId ? `${WORKSPACE_KEY}.${reviewerId}` : WORKSPACE_KEY)
  if (!saved || !Array.isArray(saved.enquiries)) {
    return reviewerId ? { enquiries: [], view: { screen: 'start' } } : migrateWorkspace()
  }
  const enquiries = saved.enquiries.filter((e) => e && typeof e.id === 'string').map((e) => ({
    ...e,
    profile: normalizeProfile(e.profile),
    language: e.language === 'de' ? 'de' as const : 'en' as const,
    drafts: normalizeDrafts(e.drafts),
  }))
  const view = saved.view
  if (view?.screen === 'start' || view?.screen === 'queue') return { enquiries, view }
  const enquiry = view && 'enquiryId' in view ? enquiries.find((e) => e.id === view.enquiryId) : null
  if (!enquiry) return { enquiries, view: { screen: 'queue' } }
  if (view.screen === 'draft' && enquiry.drafts.some((s) => s.draft.id === view.draftId)) return { enquiries, view }
  return { enquiries, view: { screen: 'form', enquiryId: enquiry.id } }
}

export function saveWorkspace(workspace: WorkspaceState, reviewerId?: string): StorageResult {
  if (reviewerId) return write(`${WORKSPACE_KEY}.${reviewerId}`, workspace)
  const result = write(WORKSPACE_KEY, workspace)
  if (result.ok) {
    try {
      localStorage.removeItem(LEGACY_WORKING_KEY)
      localStorage.removeItem(LEGACY_DRAFTS_KEY)
    } catch {
      // The new workspace has already been saved.
    }
  }
  return result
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
          claim_year_min: d.calculation.claim_year_min ?? claimYearWindow().min,
          claim_year_max: d.calculation.claim_year_max ?? claimYearWindow().max,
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
