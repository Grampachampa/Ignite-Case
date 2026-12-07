// Mirrors src/fzulg/models.py — keep in sync.

export type Source = 'user' | 'extracted' | 'estimated'
export type Language = 'en' | 'de'
export type ClaimYear = 'current' | 'past'
export type Confidence = 'strong' | 'needs_review' | 'weak'
export type TriState = 'yes' | 'no' | 'unsure'
export type EligibilityVerdict = 'eligible' | 'not_eligible' | 'unsure'
export type SmeStatus = 'sme' | 'not_sme' | 'unknown'

export type FieldPrimitive = string | number | boolean | null

export interface FieldValue {
  value: FieldPrimitive
  source: Source | null
  estimate_note: string | null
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
] as const

export type FieldKey = (typeof FIELD_KEYS)[number]

export const COST_FIELDS: readonly FieldKey[] = [
  'personnel_costs_eur',
  'contractor_costs_eur',
  'depreciation_eur',
]

export type CompanyProfile = Record<FieldKey, FieldValue> & {
  claim_year: ClaimYear
}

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
  estimated_inputs: string[]
  warnings: string[]
  confidence: Confidence
  confidence_reason: string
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

export interface Draft {
  id: string
  created_at: string
  language: Language
  profile: CompanyProfile
  project_title: string
  project_summary: LLMSection
  technical_uncertainty: LLMSection
  rd_activities: LLMActivities
  calculation: CostCalculation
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
