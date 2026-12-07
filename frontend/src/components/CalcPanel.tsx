import { AlertTriangle, Calculator, Info, Loader2, Sparkles } from 'lucide-react'
import { FIELD_LABEL } from '../lib/fields'
import { formatEur, formatRate } from '../lib/format'
import { cn } from '../lib/utils'
import type { CostCalculation } from '../types'
import { COST_FIELDS } from '../types'
import { ConfidenceBadge } from './Provenance'
import { Badge } from './ui/badge'
import { Alert, Card, Skeleton } from './ui/card'

function Row({ label, value, sub, strong, muted }: { label: string; value: string; sub?: string; strong?: boolean; muted?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-3 py-1.5">
      <div className="min-w-0">
        <div className={cn('text-[13px]', strong ? 'font-medium text-zinc-900' : 'text-zinc-600', muted && 'text-zinc-400')}>{label}</div>
        {sub && <div className="text-[11px] text-zinc-400">{sub}</div>}
      </div>
      <div className={cn('text-[13px] tabular whitespace-nowrap', strong ? 'font-semibold text-zinc-900' : 'text-zinc-800', muted && 'text-zinc-400')}>
        {value}
      </div>
    </div>
  )
}

export function CalcPanel({ calc, loading, error }: { calc: CostCalculation | null; loading: boolean; error: string | null }) {
  const missingCost = calc?.missing_inputs.filter((k) => (COST_FIELDS as readonly string[]).includes(k)) ?? []
  const missingOther = calc?.missing_inputs.filter((k) => !(COST_FIELDS as readonly string[]).includes(k)) ?? []

  return (
    <Card className="overflow-hidden">
      <div className="flex items-center gap-2 border-b border-zinc-100 px-4 py-3">
        <Calculator className="size-4 text-zinc-400" />
        <h2 className="text-sm font-semibold">Live calculation</h2>
        {loading && <Loader2 className="size-3.5 animate-spin text-zinc-400" aria-label="Updating" />}
        <div className="ml-auto">{calc && <ConfidenceBadge confidence={calc.confidence} />}</div>
      </div>

      {error && !calc && (
        <div className="p-4">
          <Alert tone="red">Calculation unavailable: {error}</Alert>
        </div>
      )}

      {!calc && !error && (
        <div className="space-y-3 p-4">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="flex justify-between">
              <Skeleton className="h-3.5 w-28" />
              <Skeleton className="h-3.5 w-16" />
            </div>
          ))}
          <Skeleton className="mt-4 h-14 w-full" />
        </div>
      )}

      {calc && (
        <div className={cn('transition-opacity', loading && 'opacity-70')}>
          <div className="px-4 pt-2 pb-1">
            <Row label="Personnel costs" value={formatEur(calc.personnel_costs)} />
            <Row
              label="Contractor costs"
              sub={`${formatEur(calc.contractor_costs)} × 70% eligible`}
              value={formatEur(calc.contractor_eligible)}
            />
            <Row label="Depreciation" value={formatEur(calc.depreciation)} />
            <div className="my-1 border-t border-dashed border-zinc-200" />
            {calc.cap_applied && <Row label="Before cap" value={formatEur(calc.eligible_before_cap)} muted />}
            <Row
              label="Eligible costs"
              value={formatEur(calc.eligible_costs)}
              strong
              sub={calc.cap_applied ? `Capped at ${formatEur(calc.cap)}` : `Cap ${formatEur(calc.cap)} / year`}
            />
            <div className="flex items-center justify-between gap-3 py-1.5">
              <span className="text-[13px] text-zinc-600">SME status</span>
              {calc.sme_status === 'sme' ? (
                <Badge tone="green">SME</Badge>
              ) : calc.sme_status === 'not_sme' ? (
                <Badge tone="neutral">Not an SME</Badge>
              ) : (
                <Badge tone="amber">Unknown</Badge>
              )}
            </div>
            <Row label="Funding rate" value={calc.rate === null ? '25% or 35%' : formatRate(calc.rate)} />
            {calc.cap_applied && (
              <div className="mt-1">
                <Badge tone="amber">Cap of {formatEur(calc.cap)} applied</Badge>
              </div>
            )}
          </div>

          <div className="mx-4 mt-2 mb-4 rounded-lg bg-gradient-to-br from-brand-50 to-white p-3.5 ring-1 ring-brand-100">
            <div className="text-[11px] font-medium tracking-wide text-brand-700 uppercase">Indicative tax credit</div>
            {calc.tax_credit !== null ? (
              <div className="mt-1 text-2xl font-semibold tracking-tight text-zinc-900 tabular">{formatEur(calc.tax_credit)}</div>
            ) : (
              <div className="mt-1.5 grid grid-cols-2 gap-3">
                <div>
                  <div className="text-lg font-semibold tracking-tight text-zinc-900 tabular">{formatEur(calc.tax_credit_if_sme)}</div>
                  <div className="text-[11px] text-zinc-500">if SME (35%)</div>
                </div>
                <div>
                  <div className="text-lg font-semibold tracking-tight text-zinc-900 tabular">{formatEur(calc.tax_credit_if_not_sme)}</div>
                  <div className="text-[11px] text-zinc-500">if not SME (25%)</div>
                </div>
              </div>
            )}
          </div>

          {(missingCost.length > 0 || missingOther.length > 0 || calc.estimated_inputs.length > 0 || calc.warnings.length > 0) && (
            <div className="space-y-2 border-t border-zinc-100 bg-zinc-50/50 p-3">
              {missingCost.length > 0 && (
                <Alert tone="amber" className="flex gap-2">
                  <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
                  <div>
                    <span className="font-medium">Missing — counted as 0: </span>
                    {missingCost.map(FIELD_LABEL).join(', ')}
                  </div>
                </Alert>
              )}
              {missingOther.length > 0 && (
                <Alert tone="amber" className="flex gap-2">
                  <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
                  <div>
                    <span className="font-medium">Missing: </span>
                    {missingOther.map(FIELD_LABEL).join(', ')}
                    {calc.sme_status === 'unknown' && ' — SME status cannot be determined.'}
                  </div>
                </Alert>
              )}
              {calc.estimated_inputs.length > 0 && (
                <div className="flex gap-2 rounded-lg bg-violet-50 px-3 py-2.5 text-[13px] leading-relaxed text-violet-900 ring-1 ring-violet-200/80 ring-inset">
                  <Sparkles className="mt-0.5 size-3.5 shrink-0" />
                  <div>
                    <span className="font-medium">Based on AI estimates: </span>
                    {calc.estimated_inputs.map(FIELD_LABEL).join(', ')}
                  </div>
                </div>
              )}
              {calc.warnings.map((w) => (
                <Alert key={w} tone="neutral" className="flex gap-2">
                  <Info className="mt-0.5 size-3.5 shrink-0 text-zinc-400" />
                  <div>{w}</div>
                </Alert>
              ))}
            </div>
          )}

          <p className="border-t border-zinc-100 px-4 py-2.5 text-[11px] leading-relaxed text-zinc-500">
            {calc.confidence_reason}
            {error && <span className="block text-red-600">Last update failed: {error}</span>}
          </p>
        </div>
      )}
    </Card>
  )
}
