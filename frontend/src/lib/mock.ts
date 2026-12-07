// Dev-only fake backend, activated with `?mock=1`. Mirrors the documented contract
// closely enough for visual testing; the real logic lives in the Python backend.
import type { Api } from './api'
import { ApiError } from './api'
import { FIELD_LABEL, isMissing, normalizeProfile, numValue } from './fields'
import type { CompanyProfile, CostCalculation, Draft, FieldKey, Note } from '../types'
import { COST_FIELDS, FIELD_KEYS } from '../types'

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))
const uid = () => Math.random().toString(16).slice(2) + Date.now().toString(16)

const EXTRACTED: Partial<Record<FieldKey, { value: string | number | boolean; note?: string }>> = {
  company_name: { value: 'Muster Robotics GmbH' },
  registered_in_germany: { value: true },
  company_activity: { value: 'Develops machine-vision systems for autonomous warehouse robots.' },
  employees: { value: 84 },
  annual_revenue_eur: { value: 12_400_000, note: 'Converted from "EUR 12.4 million" in the document.' },
  project_description: {
    value:
      'Development of a self-calibrating stereo vision module that keeps depth estimation accurate under ' +
      'changing lighting and vibration. Existing calibration methods drift after a few hours of operation; it is ' +
      'unclear whether online calibration from natural scene features can reach sub-millimetre accuracy on embedded hardware.',
  },
  project_headcount: { value: 6 },
  personnel_costs_eur: { value: 480_000 },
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
      p[k] = { value: d.value, source, estimate_note: d.note ?? null }
      filled.push(k)
    }
  }
  return { profile: p, filled_fields: filled }
}

export function mockCalc(p: CompanyProfile): CostCalculation {
  const personnel = numValue(p, 'personnel_costs_eur') ?? 0
  const contractors = numValue(p, 'contractor_costs_eur') ?? 0
  const dep = numValue(p, 'depreciation_eur') ?? 0
  const contractorEligible = contractors * 0.7
  const before = personnel + contractorEligible + dep
  const cap = 12_000_000
  const eligible = Math.min(before, cap)
  const emp = numValue(p, 'employees')
  const rev = numValue(p, 'annual_revenue_eur')
  let sme: CostCalculation['sme_status'] = 'unknown'
  if ((emp !== null && emp >= 250) || (rev !== null && rev > 50_000_000)) sme = 'not_sme'
  else if (emp !== null && rev !== null) sme = 'sme'
  const rate = sme === 'sme' ? 0.35 : sme === 'not_sme' ? 0.25 : null
  const relevant: FieldKey[] = [...COST_FIELDS, 'employees', 'annual_revenue_eur']
  const missing = relevant.filter((k) => isMissing(p[k]))
  const estimated = relevant.filter((k) => !isMissing(p[k]) && p[k].source === 'estimated')
  const warnings: string[] = []
  if (before > cap) warnings.push('Eligible costs exceed the annual cap of EUR 12,000,000; the cap was applied.')
  const missingCost = COST_FIELDS.filter((k) => isMissing(p[k]))
  return {
    personnel_costs: personnel,
    contractor_costs: contractors,
    contractor_eligible: contractorEligible,
    depreciation: dep,
    eligible_before_cap: before,
    cap,
    cap_applied: before > cap,
    eligible_costs: eligible,
    sme_status: sme,
    rate,
    tax_credit: rate === null ? null : eligible * rate,
    tax_credit_if_sme: eligible * 0.35,
    tax_credit_if_not_sme: eligible * 0.25,
    missing_inputs: missing,
    estimated_inputs: estimated,
    warnings,
    confidence: missingCost.length ? 'weak' : estimated.length ? 'needs_review' : 'strong',
    confidence_reason: missingCost.length
      ? `Missing: ${missingCost.map(FIELD_LABEL).join(', ')} (counted as 0).`
      : estimated.length
        ? `Based on estimated inputs: ${estimated.map(FIELD_LABEL).join(', ')}.`
        : 'All cost inputs provided by the user or documents.',
  }
}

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
    return fill(profile, 'estimated', ESTIMATES)
  },
  async calculate(profile) {
    await sleep(120)
    return mockCalc(profile)
  },
  async draft(profile, language) {
    await sleep(2200)
    if (isMissing(profile.project_description)) throw new ApiError('A project description is required.', 422)
    const calc = mockCalc(profile)
    const reg = profile.registered_in_germany.value
    const registered = reg === true ? 'yes' : reg === false ? 'no' : 'unsure'
    const notes: Note[] = []
    for (const k of calc.missing_inputs)
      notes.push({ origin: 'system', severity: 'warning', text: `${FIELD_LABEL(k)} is missing and was counted as 0.` })
    for (const k of FIELD_KEYS)
      if (!isMissing(profile[k]) && profile[k].source === 'estimated')
        notes.push({ origin: 'system', severity: 'info', text: `${FIELD_LABEL(k)} is an AI estimate: ${profile[k].estimate_note ?? ''}` })
    if (profile.claim_year === 'past')
      notes.push({ origin: 'system', severity: 'info', text: 'Claim relates to a previous year; current rules were assumed.' })
    notes.push({ origin: 'llm', severity: 'warning', text: 'Quantify the target accuracy and the current state of the art to strengthen the uncertainty statement.' })
    notes.push({ origin: 'llm', severity: 'info', text: 'Confirm that the university partner contract is a commissioned R&D contract.' })
    const draft: Draft = {
      id: uid(),
      created_at: new Date().toISOString(),
      language,
      profile,
      project_title:
        language === 'de'
          ? 'Selbstkalibrierendes Stereo-Vision-Modul für autonome Lagerroboter'
          : 'Self-calibrating stereo vision module for autonomous warehouse robots',
      project_summary: {
        content:
          'The project develops a stereo vision module that continuously recalibrates itself during operation, using natural scene features instead of calibration targets. The goal is stable sub-millimetre depth accuracy on embedded hardware despite vibration and changing lighting.',
        confidence: 'strong',
        confidence_reason: 'The description states objective, approach and target clearly.',
      },
      technical_uncertainty: {
        content:
          'It is not known whether online calibration from natural features can achieve sub-millimetre accuracy within the compute budget of an embedded processor. Published methods either require calibration targets or run on desktop GPUs; their behaviour under continuous vibration is undocumented.',
        confidence: 'needs_review',
        confidence_reason: 'The target accuracy and compute budget are not quantified in the source.',
      },
      rd_activities: {
        items: [
          { activity: 'Feature-based calibration model', description: 'Design and evaluate algorithms that estimate extrinsic drift from natural scene features.', maps_to: 'Calibration drift after hours of operation' },
          { activity: 'Embedded optimisation', description: 'Systematically test model variants against latency and memory limits on the target SoC.', maps_to: 'Embedded hardware constraint' },
          { activity: 'Robustness experiments', description: 'Controlled vibration and lighting experiments to validate accuracy over long runs.', maps_to: 'Changing lighting and vibration' },
        ],
        confidence: 'needs_review',
        confidence_reason: 'Activities are inferred from the description; confirm with the client.',
      },
      calculation: calc,
      eligibility: {
        verdict: registered === 'no' ? 'not_eligible' : registered === 'yes' ? 'eligible' : 'unsure',
        registered_in_germany: registered,
        genuine_rd: 'yes',
        reasoning:
          'The project addresses an open technical question with uncertain outcome and follows a systematic experimental approach, which goes beyond routine engineering.',
      },
      notes,
    }
    return draft
  },
  async exportDraft(draft, format) {
    await sleep(800)
    const blob = new Blob([JSON.stringify(draft, null, 2)], { type: 'application/octet-stream' })
    return { blob, filename: `mock_draft.${format}.json` }
  },
}
