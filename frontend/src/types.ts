// Mirrors src/fzulg/models.py — keep in sync.

export type Source = 'user' | 'extracted' | 'estimated'
export type Language = 'en' | 'de'
export type ClaimYearStatus = 'ok' | 'past' | 'future' | 'out_of_window' | 'missing'
export type Confidence = 'strong' | 'needs_review' | 'weak'
export type TriState = 'yes' | 'no' | 'unsure'
export type EligibilityVerdict = 'eligible' | 'not_eligible' | 'unsure'
export type SmeStatus = 'sme' | 'not_sme' | 'unknown'
export type DraftKind = 'claim' | 'assessment'
export type ExportMode = 'review' | 'clean'
export type ExportFormat = 'pdf' | 'docx'

export type FieldPrimitive = string | number | boolean | null

export interface FieldValue {
  value: FieldPrimitive
  source: Source | null
  estimate_note: string | null
  /** Verbatim quote from the uploaded document / pasted text that states the value (extracted values only). */
  source_excerpt: string | null
}

export const FIELD_KEYS = [
  'company_name',
  'registered_in_germany',
  'company_activity',
  'employees',
  'annual_revenue_eur',
  'project_description',
  'project_headcount',
  'project_time_share_pct',
  'personnel_costs_eur',
  'contractor_costs_eur',
  'depreciation_eur',
  'claim_year',
] as const

export type FieldKey = (typeof FIELD_KEYS)[number]

export const COST_FIELDS: readonly FieldKey[] = [
  'personnel_costs_eur',
  'contractor_costs_eur',
  'depreciation_eur',
]

/** Fields the calculation uses: unconfirmed AI estimates here are excluded from the headline figures. */
export const CALC_FIELDS: readonly FieldKey[] = [...COST_FIELDS, 'employees', 'annual_revenue_eur']

export type CompanyProfile = Record<FieldKey, FieldValue>

/** Outcome if all unconfirmed AI estimates turn out to be right. Never part of the claim figures. */
export interface CostScenario {
  eligible_costs: number
  cap_applied: boolean
  sme_status: SmeStatus
  rate: number | null
  tax_credit: number | null
  tax_credit_if_sme: number
  tax_credit_if_not_sme: number
}

/** Headline figures use only consultant-entered and extracted values; unconfirmed estimates only feed `scenario`. */
export interface CostCalculation {
  personnel_costs: number
  contractor_costs: number
  contractor_eligible: number
  depreciation: number
  eligible_before_cap: number
  cap: number
  cap_applied: boolean
  eligible_costs: number
  sme_status: SmeStatus
  rate: number | null
  tax_credit: number | null
  tax_credit_if_sme: number
  tax_credit_if_not_sme: number
  missing_inputs: string[]
  /** Calc-relevant fields holding unconfirmed AI estimates (excluded from the headline figures). */
  estimated_inputs: string[]
  /** Present iff estimated_inputs is non-empty. */
  scenario?: CostScenario | null
  warnings: string[]
  confidence: Confidence
  confidence_reason: string
  /** out_of_window years cannot be claimed (drafting is blocked); past/future are allowed with a note. */
  claim_year_status: ClaimYearStatus
  claim_year_message: string | null
  /** Claimable window (inclusive). */
  claim_year_min: number
  claim_year_max: number
}

export interface LLMSection {
  content: string
  confidence: Confidence
  confidence_reason: string
}

export interface RDActivity {
  activity: string
  description: string
  maps_to: string
}

export interface LLMActivities {
  items: RDActivity[]
  confidence: Confidence
  confidence_reason: string
}

export interface Eligibility {
  verdict: EligibilityVerdict
  registered_in_germany: TriState
  genuine_rd: TriState
  reasoning: string
}

export interface Note {
  origin: 'system' | 'llm'
  severity: 'info' | 'warning'
  text: string
}

export interface AssessmentMemo {
  why_not_rd: string
  what_would_change: string[]
}

/**
 * kind "claim": technical_uncertainty, rd_activities and calculation are set, assessment is null.
 * kind "assessment" (not eligible): assessment is set; the other three are null.
 */
export interface Draft {
  id: string
  created_at: string
  kind: DraftKind
  language: Language
  profile: CompanyProfile
  project_title: string
  project_summary: LLMSection
  technical_uncertainty: LLMSection | null
  rd_activities: LLMActivities | null
  calculation: CostCalculation | null
  assessment: AssessmentMemo | null
  eligibility: Eligibility
  notes: Note[]
}

export interface ExtractResponse {
  profile: CompanyProfile
  filled_fields: string[]
}

export interface Health {
  status: string
  llm_mode: string
}
