// Dev-only fake backend, activated with `?mock=1`. Mirrors the documented contract
// closely enough for visual testing; the real logic lives in the Python backend.
import type { Api } from './api'
import { ApiError, validationMessages } from './api'
import { FIELD_LABEL, isMissing, normalizeProfile, numValue } from './fields'
import type { CompanyProfile, CostCalculation, Draft, FieldKey, Note } from '../types'
import { CALC_FIELDS, COST_FIELDS, FIELD_KEYS } from '../types'

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))
const uid = () => Math.random().toString(16).slice(2) + Date.now().toString(16)

const EXTRACTED: Partial<Record<FieldKey, { value: string | number | boolean; note?: string; excerpt?: string }>> = {
  company_name: { value: 'Muster Robotics GmbH', excerpt: 'Muster Robotics GmbH, Am Sandtorkai 12, 20457 Hamburg' },
  registered_in_germany: { value: true, excerpt: 'registered with the commercial register of the Hamburg local court (HRB 123456)' },
  company_activity: { value: 'Develops machine-vision systems for autonomous warehouse robots.' },
  employees: { value: 84, excerpt: 'The company currently employs 84 people' },
  annual_revenue_eur: {
    value: 12_400_000,
    note: 'Converted from "EUR 12.4 million" in the document.',
    excerpt: 'revenue of EUR 12.4 million in the last financial year',
  },
  project_description: {
    value:
      'Development of a self-calibrating stereo vision module that keeps depth estimation accurate under ' +
      'changing lighting and vibration. Existing calibration methods drift after a few hours of operation; it is ' +
      'unclear whether online calibration from natural scene features can reach sub-millimetre accuracy on embedded hardware.',
  },
  project_headcount: { value: 6 },
  personnel_costs_eur: { value: 480_000, excerpt: 'Personnel costs of the vision team for the project: EUR 480,000' },
  claim_year: { value: new Date().getFullYear(), excerpt: `we intend to claim the research allowance for the ${new Date().getFullYear()} financial year` },
}

const ESTIMATES: Partial<Record<FieldKey, { value: number; note: string }>> = {
  project_time_share_pct: { value: 60, note: 'Estimated: typical share for a dedicated R&D team of 6 in a company of this size.' },
  contractor_costs_eur: { value: 40_000, note: 'Estimated from the mention of an external university partner; no amount stated.' },
  depreciation_eur: { value: 15_000, note: 'Estimated: test rigs and cameras for a vision project of this scale.' },
}

function fill(profile: CompanyProfile, source: 'extracted' | 'estimated', data: typeof EXTRACTED) {
  const p = normalizeProfile(structuredClone(profile))
  const filled: string[] = []
  for (const k of FIELD_KEYS) {
    const d = data[k]
    if (d && isMissing(p[k])) {
      const excerpt = source === 'extracted' && 'excerpt' in d ? (d.excerpt ?? null) : null
      p[k] = { value: d.value, source, estimate_note: d.note ?? null, source_excerpt: excerpt }
      filled.push(k)
    }
  }
  return { profile: p, filled_fields: filled }
}

type SmeStatus = CostCalculation['sme_status']

const FZULG_FIRST_YEAR = 2020
const RETROACTIVE_YEARS = 4

/** Mirrors calc.check_claim_year. */
function checkClaimYear(p: CompanyProfile) {
  const current = new Date().getFullYear()
  const lo = Math.max(FZULG_FIRST_YEAR, current - RETROACTIVE_YEARS)
  const hi = current
  const v = p.claim_year?.value
  const year = typeof v === 'number' ? v : null
  let status: CostCalculation['claim_year_status'] = 'ok'
  let message: string | null = null
  if (year === null) [status, message] = ['missing', `No claim year given; the window for a claim is currently ${lo}-${hi}.`]
  else if (year < FZULG_FIRST_YEAR)
    [status, message] = ['out_of_window', `${year} cannot be claimed: the FZulG only covers R&D costs from ${FZULG_FIRST_YEAR}.`]
  else if (year < lo)
    [status, message] = [
      'out_of_window',
      `${year} is more than ${RETROACTIVE_YEARS} years back and can no longer be claimed (claimable years: ${lo}-${hi}).`,
    ]
  else if (year > hi)
    [status, message] = [
      'future',
      `${year} is a future year. The BSFZ can certify the project in advance, but the credit can only be claimed with the tax return after that year has ended.`,
    ]
  else if (year < hi)
    [status, message] = [
      'past',
      `Retroactive claim for ${year}. This draft applies the current rules (70% contractor share, EUR 12M cap, 25%/35% rates); verify the figures that applied in that year.`,
    ]
  return { claim_year_status: status, claim_year_message: message, claim_year_min: lo, claim_year_max: hi }
}

function core(p: CompanyProfile, includeEstimates: boolean) {
  const num = (k: FieldKey) => (!includeEstimates && p[k]?.source === 'estimated' ? null : numValue(p, k))
  const personnel = num('personnel_costs_eur') ?? 0
  const contractors = num('contractor_costs_eur') ?? 0
  const dep = num('depreciation_eur') ?? 0
  const contractorEligible = contractors * 0.7
  const before = personnel + contractorEligible + dep
  const cap = 12_000_000
  const eligible = Math.min(before, cap)
  const emp = num('employees')
  const rev = num('annual_revenue_eur')
  let sme: SmeStatus = 'unknown'
  if ((emp !== null && emp >= 250) || (rev !== null && rev > 50_000_000)) sme = 'not_sme'
  else if (emp !== null && rev !== null) sme = 'sme'
  const rate = sme === 'sme' ? 0.35 : sme === 'not_sme' ? 0.25 : null
  return { personnel, contractors, contractorEligible, dep, before, cap, eligible, sme, rate, num }
}

/** Mirrors calc.py: unconfirmed AI estimates are excluded from the headline figures and only feed `scenario`. */
export function mockCalc(p: CompanyProfile): CostCalculation {
  const c = core(p, false)
  const estimated = CALC_FIELDS.filter((k) => !isMissing(p[k]) && p[k].source === 'estimated')
  const missingCost = COST_FIELDS.filter((k) => isMissing(p[k]))
  const missing: string[] = [...missingCost]
  if (c.sme === 'unknown') missing.push(...(['employees', 'annual_revenue_eur'] as const).filter((k) => isMissing(p[k])))
  const warnings: string[] = []
  if (c.before > c.cap) warnings.push('Eligible costs exceed the annual cap of EUR 12,000,000; the cap was applied.')
  if (c.sme === 'unknown') warnings.push('SME status could not be determined; both the 25% and 35% outcomes are shown.')
  const year = checkClaimYear(p)
  if (year.claim_year_status === 'out_of_window' && year.claim_year_message) warnings.push(year.claim_year_message)
  let scenario: CostCalculation['scenario'] = null
  if (estimated.length) {
    const s = core(p, true)
    scenario = {
      eligible_costs: s.eligible,
      cap_applied: s.before > s.cap,
      sme_status: s.sme,
      rate: s.rate,
      tax_credit: s.rate === null ? null : s.eligible * s.rate,
      tax_credit_if_sme: s.eligible * 0.35,
      tax_credit_if_not_sme: s.eligible * 0.25,
    }
  }
  const confidence = missingCost.length ? 'weak' : estimated.length || c.sme === 'unknown' ? 'needs_review' : 'strong'
  return {
    personnel_costs: c.personnel,
    contractor_costs: c.contractors,
    contractor_eligible: c.contractorEligible,
    depreciation: c.dep,
    eligible_before_cap: c.before,
    cap: c.cap,
    cap_applied: c.before > c.cap,
    eligible_costs: c.eligible,
    sme_status: c.sme,
    rate: c.rate,
    tax_credit: c.rate === null ? null : c.eligible * c.rate,
    tax_credit_if_sme: c.eligible * 0.35,
    tax_credit_if_not_sme: c.eligible * 0.25,
    missing_inputs: missing,
    estimated_inputs: estimated,
    scenario,
    warnings,
    confidence,
    confidence_reason: missingCost.length
      ? 'One or more cost components are missing and were counted as 0.'
      : estimated.length
        ? 'Unconfirmed AI estimates are excluded from these figures.'
        : c.sme === 'unknown'
          ? 'Calculation is complete, but SME status is undetermined.'
          : 'All inputs were provided or extracted from source documents.',
    ...year,
  }
}

/** Mirrors the CompanyProfile model validator: 422 with FastAPI's `detail` list. */
function validate(p: CompanyProfile) {
  const errors: string[] = []
  for (const k of FIELD_KEYS) {
    const v = p[k]?.value
    if (v === null || v === undefined || v === '') continue
    const label = FIELD_LABEL(k)
    if (k === 'registered_in_germany') {
      if (typeof v !== 'boolean') errors.push(`${label} must be true or false`)
    } else if (k === 'company_name' || k === 'company_activity' || k === 'project_description') {
      if (typeof v !== 'string') errors.push(`${label} must be text`)
    } else if (typeof v !== 'number' || !Number.isFinite(v)) errors.push(`${label} must be a number`)
    else if (v < 0) errors.push(`${label} must not be negative`)
    else if (k === 'project_time_share_pct' && v > 100) errors.push(`${label} must be between 0 and 100`)
    else if (k === 'claim_year' && (v < 1000 || v > 9999)) errors.push(`${label} must be a year such as ${new Date().getFullYear()}`)
    else if ((k === 'employees' || k === 'project_headcount' || k === 'claim_year') && !Number.isInteger(v))
      errors.push(`${label} must be a whole number`)
  }
  if (errors.length) {
    const detail = [{ type: 'value_error', loc: ['body', 'profile'], msg: `Value error, ${errors.join('; ')}` }]
    const details = validationMessages(detail)
    throw new ApiError(details.length === 1 ? details[0] : `${details.length} inputs are invalid`, 422, details.length > 1 ? details : [])
  }
}

const words = (s: unknown) => (typeof s === 'string' ? s.trim().split(/\s+/).filter(Boolean).length : 0)

export const mockApi: Api = {
  async health() {
    return { status: 'ok', llm_mode: 'fake' }
  },
  async extract({ files, text, profile }) {
    await sleep(1400)
    if (!files.length && !text?.trim()) throw new ApiError('Provide at least one file or some text.', 400)
    return fill(profile ?? normalizeProfile(null), 'extracted', EXTRACTED)
  },
  async estimate(profile) {
    await sleep(1200)
    validate(profile)
    return fill(profile, 'estimated', ESTIMATES)
  },
  async calculate(profile) {
    await sleep(120)
    validate(profile)
    return mockCalc(profile)
  },
  async draft(profile, language) {
    await sleep(2200)
    validate(profile)
    if (isMissing(profile.project_description)) throw new ApiError('A project description is required.', 422)
    const calc = mockCalc(profile)
    if (calc.claim_year_status === 'out_of_window') throw new ApiError(calc.claim_year_message ?? 'Claim year cannot be claimed.', 422)
    const yearNote: Note | null =
      calc.claim_year_message && calc.claim_year_status !== 'ok'
        ? { origin: 'system', severity: calc.claim_year_status === 'missing' ? 'warning' : 'info', text: calc.claim_year_message }
        : null
    const reg = profile.registered_in_germany.value
    const registered = reg === true ? 'yes' : reg === false ? 'no' : 'unsure'
    const desc = String(profile.project_description.value)
    // Demo triggers: "routine" / "website" / "ERP" in the description -> not R&D; < 25 words -> too thin to judge.
    const genuineRd = /routine|website|\bERP\b/i.test(desc) ? 'no' : words(desc) < 25 ? 'unsure' : 'yes'
    const verdict = registered === 'no' || genuineRd === 'no' ? 'not_eligible' : registered === 'yes' && genuineRd === 'yes' ? 'eligible' : 'unsure'
    const regText = {
      yes: 'The company is registered in Germany.',
      no: 'The company is not registered in Germany, which FZulG requires (German tax liability).',
      unsure: 'It is unknown whether the company is registered in Germany.',
    }[registered]
    const rdText = {
      yes: 'The project addresses an open technical question with uncertain outcome and follows a systematic experimental approach, which goes beyond routine engineering.',
      no: 'The described work applies established tools and known solutions; no technical uncertainty is apparent.',
      unsure: 'The description is too brief to judge whether the work involves genuine technical uncertainty.',
    }[genuineRd]
    const notes: Note[] = []
    const base = {
      id: uid(),
      created_at: new Date().toISOString(),
      language,
      profile,
      eligibility: { verdict, registered_in_germany: registered, genuine_rd: genuineRd, reasoning: `${regText} ${rdText}` },
    } as const

    if (verdict === 'not_eligible') {
      notes.push({ origin: 'llm', severity: 'warning', text: 'Discuss with the client whether any part of the work had an uncertain technical outcome.' })
      notes.push({ origin: 'llm', severity: 'info', text: 'Ask for internal documentation of experiments, prototypes or failed approaches.' })
      if (yearNote) notes.push(yearNote)
      return {
        ...base,
        kind: 'assessment',
        project_title: language === 'de' ? 'Neuer Kundenshop mit ERP-Anbindung' : 'New customer web shop with ERP integration',
        project_summary: {
          content:
            'The company is building a new customer-facing web shop on a standard e-commerce platform and connecting it to its existing ERP system through the vendor’s documented interfaces.',
          confidence: 'strong',
          confidence_reason: 'The description clearly states what is being built.',
        },
        technical_uncertainty: null,
        rd_activities: null,
        calculation: null,
        assessment: {
          why_not_rd:
            genuineRd === 'no'
              ? 'The project configures and integrates established software using documented interfaces. The outcome is technically predictable; the open questions are about effort and scope, not about whether a solution exists.'
              : 'The project itself may involve R&D, but the company is not registered in Germany, so it cannot claim the Forschungszulage.',
          what_would_change: [
            'A technical problem for which no known solution existed at the start of the project.',
            'Evidence of systematic experimentation, e.g. prototypes, test series or discarded approaches.',
            'Development of new algorithms or data models rather than configuration of existing products.',
          ],
        },
        notes,
      } satisfies Draft
    }

    for (const k of calc.missing_inputs)
      if ((COST_FIELDS as readonly string[]).includes(k))
        notes.push({ origin: 'system', severity: 'warning', text: `${FIELD_LABEL(k)} is missing and was counted as 0.` })
    for (const k of FIELD_KEYS)
      if (!isMissing(profile[k]) && profile[k].source === 'estimated')
        notes.push({ origin: 'system', severity: 'info', text: `${FIELD_LABEL(k)} is an unconfirmed AI estimate: ${profile[k].estimate_note ?? ''}` })
    if (yearNote) notes.push(yearNote)
    notes.push({ origin: 'llm', severity: 'warning', text: 'Quantify the target accuracy and the current state of the art to strengthen the uncertainty statement.' })
    notes.push({ origin: 'llm', severity: 'info', text: 'Confirm that the university partner contract is a commissioned R&D contract.' })
    return {
      ...base,
      kind: 'claim',
      project_title:
        language === 'de'
          ? 'Selbstkalibrierendes Stereo-Vision-Modul für autonome Lagerroboter'
          : 'Self-calibrating stereo vision module for autonomous warehouse robots',
      project_summary: {
        content:
          'The project develops a stereo vision module that continuously recalibrates itself during operation, using natural scene features instead of calibration targets. The goal is stable sub-millimetre depth accuracy on embedded hardware despite vibration and changing lighting.\n\nThe module is intended for the company’s next generation of autonomous warehouse robots, where today’s target-based calibration requires a service visit every few weeks.',
        confidence: 'strong',
        confidence_reason: 'The description states objective, approach and target clearly.',
      },
      technical_uncertainty: {
        content:
          'It is not known whether online calibration from natural features can achieve sub-millimetre accuracy within the compute budget of an embedded processor. Published methods either require calibration targets or run on desktop GPUs; their behaviour under continuous vibration is undocumented.',
        confidence: genuineRd === 'unsure' ? 'weak' : 'needs_review',
        confidence_reason:
          genuineRd === 'unsure'
            ? 'The description gives almost no detail on what is technically uncertain.'
            : 'The target accuracy and compute budget are not quantified in the source.',
      },
      rd_activities: {
        items:
          genuineRd === 'unsure'
            ? []
            : [
                { activity: 'Feature-based calibration model', description: 'Design and evaluate algorithms that estimate extrinsic drift from natural scene features.', maps_to: 'Calibration drift after hours of operation' },
                { activity: 'Embedded optimisation', description: 'Systematically test model variants against latency and memory limits on the target SoC.', maps_to: 'Embedded hardware constraint' },
                { activity: 'Robustness experiments', description: 'Controlled vibration and lighting experiments to validate accuracy over long runs.', maps_to: 'Changing lighting and vibration' },
              ],
        confidence: genuineRd === 'unsure' ? 'weak' : 'needs_review',
        confidence_reason:
          genuineRd === 'unsure'
            ? 'No activity could be identified that clearly qualifies as R&D.'
            : 'Activities are inferred from the description; confirm with the client.',
      },
      calculation: calc,
      assessment: null,
      notes,
    } satisfies Draft
  },
  async exportDraft(draft, format, mode) {
    await sleep(800)
    const blob = new Blob([JSON.stringify({ mode, draft }, null, 2)], { type: 'application/octet-stream' })
    return { blob, filename: `mock_draft_${mode}.${format}.json` }
  },
}
