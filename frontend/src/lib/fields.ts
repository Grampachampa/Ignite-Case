import type { CompanyProfile, Confidence, FieldKey, FieldValue } from '../types'
import { FIELD_KEYS } from '../types'

export type FieldType = 'str' | 'text' | 'bool' | 'int' | 'float' | 'eur' | 'pct'

export interface FieldSpec {
  key: FieldKey
  /** Label as in FIELD_SPECS (models.py). */
  label: string
  type: FieldType
  help?: string
  placeholder?: string
}

// Mirrors FIELD_SPECS in models.py (same keys, labels and order).
export const FIELD_SPECS: Record<FieldKey, FieldSpec> = {
  company_name: { key: 'company_name', label: 'Company name', type: 'str', placeholder: 'e.g. Muster Robotics GmbH' },
  registered_in_germany: {
    key: 'registered_in_germany',
    label: 'Registered in Germany',
    type: 'bool',
    help: 'The company must be subject to tax in Germany to claim the Forschungszulage.',
  },
  company_activity: {
    key: 'company_activity',
    label: 'What the company does',
    type: 'str',
    placeholder: 'e.g. Develops vision systems for warehouse robots',
  },
  employees: { key: 'employees', label: 'Number of employees', type: 'int' },
  annual_revenue_eur: { key: 'annual_revenue_eur', label: 'Annual revenue (EUR)', type: 'eur' },
  project_description: {
    key: 'project_description',
    label: 'R&D project description',
    type: 'text',
    help: 'What problem is being solved, what makes it technically uncertain, what is new.',
    placeholder:
      'Describe the project in your own words. The AI will frame it for the application, but it never invents a project description.',
  },
  project_headcount: { key: 'project_headcount', label: 'People working on the project', type: 'int' },
  project_time_share_pct: {
    key: 'project_time_share_pct',
    label: 'Share of work time on project (%)',
    type: 'pct',
    help: 'Average share of these people’s working time spent on the project.',
  },
  personnel_costs_eur: {
    key: 'personnel_costs_eur',
    label: 'R&D personnel costs (EUR)',
    type: 'eur',
    help: 'Salaries of staff working on the project, for the claim year (pro rata to time on project).',
  },
  contractor_costs_eur: {
    key: 'contractor_costs_eur',
    label: 'Contractor costs (EUR)',
    type: 'eur',
    help: 'Commissioned R&D by third parties. 70% of these costs are eligible.',
  },
  depreciation_eur: {
    key: 'depreciation_eur',
    label: 'Depreciation of R&D equipment (EUR)',
    type: 'eur',
    help: 'Depreciation of movable assets used exclusively for the project.',
  },
}

export const FIELD_LABEL = (key: string): string =>
  (FIELD_SPECS as Record<string, FieldSpec | undefined>)[key]?.label ?? key

export const FORM_SECTIONS: { id: string; title: string; description: string; fields: FieldKey[] }[] = [
  {
    id: 'company',
    title: 'Company',
    description: 'Who is applying. Used for the eligibility check and SME status.',
    fields: ['company_name', 'registered_in_germany', 'company_activity', 'employees', 'annual_revenue_eur'],
  },
  {
    id: 'project',
    title: 'R&D project',
    description: 'The basis for every section of the draft.',
    fields: ['project_description', 'project_headcount', 'project_time_share_pct'],
  },
  {
    id: 'costs',
    title: 'R&D costs',
    description: 'For the claim year. Missing components are counted as 0 in the calculation.',
    fields: ['personnel_costs_eur', 'contractor_costs_eur', 'depreciation_eur'],
  },
]

export const emptyField = (): FieldValue => ({ value: null, source: null, estimate_note: null })

export function emptyProfile(): CompanyProfile {
  const p = { claim_year: 'current' } as CompanyProfile
  for (const k of FIELD_KEYS) p[k] = emptyField()
  return p
}

export function isMissing(f: FieldValue | undefined): boolean {
  if (!f) return true
  return f.value === null || f.value === undefined || (typeof f.value === 'string' && !f.value.trim())
}

export function missingFields(p: CompanyProfile): FieldKey[] {
  return FIELD_KEYS.filter((k) => isMissing(p[k]))
}

export function hasAnyValue(p: CompanyProfile): boolean {
  return FIELD_KEYS.some((k) => !isMissing(p[k]))
}

/** Normalise a profile coming from storage / the API (fills absent keys). */
export function normalizeProfile(p: Partial<CompanyProfile> | null | undefined): CompanyProfile {
  const out = emptyProfile()
  if (!p) return out
  for (const k of FIELD_KEYS) {
    const f = p[k]
    if (f && typeof f === 'object') {
      out[k] = {
        value: f.value ?? null,
        source: f.source ?? null,
        estimate_note: f.estimate_note ?? null,
      }
    }
  }
  out.claim_year = p.claim_year === 'past' ? 'past' : 'current'
  return out
}

export function numValue(p: CompanyProfile, k: FieldKey): number | null {
  const v = p[k]?.value
  return typeof v === 'number' && Number.isFinite(v) ? v : null
}

export const confidenceRank: Record<Confidence, number> = { weak: 0, needs_review: 1, strong: 2 }

/** Holds an AI estimate the consultant has not confirmed yet. */
export const isUnconfirmedEstimate = (f: FieldValue | undefined) => !!f && !isMissing(f) && f.source === 'estimated'

export function estimatedFields(p: CompanyProfile): FieldKey[] {
  return FIELD_KEYS.filter((k) => isUnconfirmedEstimate(p[k]))
}

/** Confirming an estimate makes it a consultant value: source "user", note cleared. */
export function confirmFields(p: CompanyProfile, keys: readonly FieldKey[]): CompanyProfile {
  const next = { ...p }
  for (const k of keys) if (isUnconfirmedEstimate(next[k])) next[k] = { value: next[k].value, source: 'user', estimate_note: null }
  return next
}

/** Same inputs (values, sources, notes, claim year), ignoring key order. */
export function sameProfile(a: CompanyProfile, b: CompanyProfile): boolean {
  const x = normalizeProfile(a)
  const y = normalizeProfile(b)
  return x.claim_year === y.claim_year && FIELD_KEYS.every((k) => JSON.stringify(x[k]) === JSON.stringify(y[k]))
}

/** Label without the unit suffix, for running text ("Contractor costs" instead of "Contractor costs (EUR)"). */
export const shortLabel = (label: string) => label.replace(/\s*\((EUR|%)\)\s*$/, '')
