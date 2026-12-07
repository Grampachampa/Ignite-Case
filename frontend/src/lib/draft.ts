import { labels } from './i18n'
import type { Confidence, CostCalculation, Draft } from '../types'
import { COST_FIELDS } from '../types'

export const CONF_DOT: Record<Confidence, string> = {
  strong: 'bg-emerald-500',
  needs_review: 'bg-amber-500',
  weak: 'bg-red-500',
}

export interface ReviewItem {
  id: string
  title: string
  confidence: Confidence
}

/** Scored sections in document order (used by the toolbar summary). */
export function reviewItems(draft: Draft): ReviewItem[] {
  const L = labels(draft.language)
  // Assessment memos are not scored.
  if (draft.kind !== 'claim') return []
  const out: ReviewItem[] = [{ id: 'sec-summary', title: L.summary, confidence: draft.project_summary.confidence }]
  {
    if (draft.technical_uncertainty) out.push({ id: 'sec-uncertainty', title: L.uncertainty, confidence: draft.technical_uncertainty.confidence })
    if (draft.rd_activities) out.push({ id: 'sec-activities', title: L.activities, confidence: draft.rd_activities.confidence })
    if (draft.calculation) out.push({ id: 'sec-costs', title: L.costs, confidence: draft.calculation.confidence })
  }
  return out
}

/** Missing cost components (counted as 0 in the calculation). */
export const missingCostInputs = (c: CostCalculation | null) =>
  c ? c.missing_inputs.filter((k) => (COST_FIELDS as readonly string[]).includes(k)) : []
