import { AlertTriangle, Calculator, CalendarClock, CalendarX2, Info, Loader2, Sparkles } from 'lucide-react'
import { FIELD_LABEL, shortLabel } from '../lib/fields'
import { formatEur, formatRate } from '../lib/format'
import { cn } from '../lib/utils'
import type { CostCalculation, CostScenario, FieldKey } from '../types'
import { COST_FIELDS } from '../types'
import { ErrorList } from './ErrorList'
import { ConfidenceBadge } from './Provenance'
import { Badge } from './ui/badge'
import { Alert, Card, Skeleton } from './ui/card'

function Row({
  label,
  value,
  sub,
  strong,
  muted,
  tag,
}: {
  label: string
  value: string
  sub?: string
  strong?: boolean
  muted?: boolean
  tag?: React.ReactNode
}) {
  return (
    <div className="flex items-baseline justify-between gap-3 py-1.5">
      <div className="min-w-0">
        <div className={cn('flex flex-wrap items-center gap-x-1.5 text-[13px]', strong ? 'font-medium text-zinc-900' : 'text-zinc-600', muted && 'text-zinc-400')}>
          {label}
          {tag}
        </div>
        {sub && <div className="text-[11px] text-zinc-400">{sub}</div>}
      </div>
      <div className={cn('text-[13px] tabular whitespace-nowrap', strong ? 'font-semibold text-zinc-900' : 'text-zinc-800', muted && 'text-zinc-400')}>
        {value}
      </div>
    </div>
  )
}

const isCost = (k: string) => (COST_FIELDS as readonly string[]).includes(k)

// These backend warnings repeat what the missing-input alerts below already say.
const REDUNDANT_WARNING = /^(Missing cost inputs|SME status could not be determined)/

export function CalcPanel({
  calc,
  loading,
  error,
  onJumpToField,
}: {
  calc: CostCalculation | null
  loading: boolean
  error: unknown
  onJumpToField?: (k: FieldKey) => void
}) {
  const missingCost = calc?.missing_inputs.filter(isCost) ?? []
  const missingOther = calc?.missing_inputs.filter((k) => !isCost(k)) ?? []
  const estimated = calc?.estimated_inputs ?? []
  // The claim-year message gets its own line below, so drop the backend's copy among the warnings.
  const warnings = calc?.warnings.filter((w) => !REDUNDANT_WARNING.test(w) && w !== calc.claim_year_message) ?? []
  const yearStatus = calc?.claim_year_status ?? 'ok'
  const yearMessage = calc?.claim_year_message ?? null
  const yearBlocked = yearStatus === 'out_of_window'
  const yearNote = yearStatus !== 'ok' && !yearBlocked && yearMessage

  const costTag = (k: FieldKey) =>
    estimated.includes(k) ? (
      <span className="text-[11px] font-medium text-violet-600">estimate excluded</span>
    ) : missingCost.includes(k) ? (
      <span className="text-[11px] font-medium text-amber-700">missing</span>
    ) : null

  return (
    <Card className="overflow-hidden">
      <div className="flex items-center gap-2 border-b border-zinc-100 px-4 py-3">
        <Calculator className="size-4 text-zinc-400" />
        <h2 className="text-sm font-semibold">Live calculation</h2>
        {loading && <Loader2 className="size-3.5 animate-spin text-zinc-400" aria-label="Updating" />}
        <div className="ml-auto">{calc && <ConfidenceBadge confidence={calc.confidence} />}</div>
      </div>

      {error != null && !calc && (
        <div className="p-4">
          <Alert tone="red">
            <div className="font-medium">Calculation unavailable</div>
            <ErrorList error={error} />
          </Alert>
        </div>
      )}

      {!calc && error == null && (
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
          {yearBlocked && (
            <div className="px-4 pt-3">
              <Alert tone="red" className="flex gap-2">
                <CalendarX2 className="mt-0.5 size-4 shrink-0" />
                <div>
                  <div className="font-medium">Claim year not claimable</div>
                  <div>{yearMessage}</div>
                  {onJumpToField && (
                    <button
                      type="button"
                      onClick={() => onJumpToField('claim_year')}
                      className="mt-1 font-medium underline decoration-red-300 underline-offset-2 hover:decoration-red-700"
                    >
                      Change claim year
                    </button>
                  )}
                </div>
              </Alert>
            </div>
          )}
          <div className="px-4 pt-2 pb-1">
            <Row label="Personnel costs" value={formatEur(calc.personnel_costs)} tag={costTag('personnel_costs_eur')} />
            <Row
              label="Contractor costs"
              sub={`${formatEur(calc.contractor_costs)} × 70% eligible`}
              value={formatEur(calc.contractor_eligible)}
              tag={costTag('contractor_costs_eur')}
            />
            <Row label="Depreciation" value={formatEur(calc.depreciation)} tag={costTag('depreciation_eur')} />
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
            <div className="flex items-baseline justify-between gap-2">
              <div className="text-[11px] font-medium tracking-wide text-brand-700 uppercase">Indicative tax credit</div>
              {estimated.length > 0 && <div className="text-[11px] text-zinc-500">confirmed inputs only</div>}
            </div>
            <Credit c={calc} size="lg" />
          </div>

          {calc.scenario && <Scenario scenario={calc.scenario} estimated={estimated} onJumpToField={onJumpToField} />}

          {(missingCost.length > 0 || missingOther.length > 0 || warnings.length > 0 || yearNote) && (
            <div className="space-y-2 border-t border-zinc-100 bg-zinc-50/50 p-3">
              {yearNote && (
                <Alert tone={yearStatus === 'missing' ? 'amber' : 'neutral'} className="flex gap-2">
                  <CalendarClock className={cn('mt-0.5 size-3.5 shrink-0', yearStatus !== 'missing' && 'text-zinc-400')} />
                  <div>
                    {yearStatus === 'missing' && <span className="font-medium">Claim year: </span>}
                    {yearMessage}
                  </div>
                </Alert>
              )}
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
              {warnings.map((w) => (
                <Alert key={w} tone="neutral" className="flex gap-2">
                  <Info className="mt-0.5 size-3.5 shrink-0 text-zinc-400" />
                  <div>{w}</div>
                </Alert>
              ))}
            </div>
          )}

          <div className="border-t border-zinc-100 px-4 py-2.5 text-[11px] leading-relaxed text-zinc-500">
            {calc.confidence_reason}
            {error != null && (
              <div className="mt-1 text-red-600">
                <span className="font-medium">Last update failed: </span>
                <ErrorList error={error} />
              </div>
            )}
          </div>
        </div>
      )}
    </Card>
  )
}

function Credit({ c, size }: { c: Pick<CostScenario, 'tax_credit' | 'tax_credit_if_sme' | 'tax_credit_if_not_sme'>; size: 'lg' | 'sm' }) {
  const big = size === 'lg'
  if (c.tax_credit !== null)
    return (
      <div className={cn('font-semibold tracking-tight tabular', big ? 'mt-1 text-2xl text-zinc-900' : 'text-[15px] text-zinc-800')}>
        {formatEur(c.tax_credit)}
      </div>
    )
  return (
    <div className={cn('grid grid-cols-2 gap-3', big ? 'mt-1.5' : 'mt-0.5')}>
      {[
        { v: c.tax_credit_if_sme, l: 'if SME (35%)' },
        { v: c.tax_credit_if_not_sme, l: 'if not SME (25%)' },
      ].map((x) => (
        <div key={x.l}>
          <div className={cn('font-semibold tracking-tight tabular', big ? 'text-lg text-zinc-900' : 'text-[14px] text-zinc-800')}>{formatEur(x.v)}</div>
          <div className="text-[11px] text-zinc-500">{x.l}</div>
        </div>
      ))}
    </div>
  )
}

/** What the figures would be if the unconfirmed estimates hold — deliberately secondary to the headline. */
function Scenario({
  scenario: s,
  estimated,
  onJumpToField,
}: {
  scenario: CostScenario
  estimated: string[]
  onJumpToField?: (k: FieldKey) => void
}) {
  return (
    <div className="mx-4 mb-4 rounded-lg border border-dashed border-violet-300/80 bg-violet-50/30 p-3">
      <div className="flex items-center gap-1.5 text-[12px] font-medium text-violet-800">
        <Sparkles className="size-3.5" />
        Scenario incl. {estimated.length} unconfirmed AI estimate{estimated.length === 1 ? '' : 's'}
      </div>
      <dl className="mt-2 grid grid-cols-[1fr_auto] gap-x-3 gap-y-1 text-[12px]">
        <dt className="text-zinc-500">Eligible costs</dt>
        <dd className="text-right text-zinc-700 tabular">{formatEur(s.eligible_costs)}</dd>
        <dt className="text-zinc-500">Funding rate</dt>
        <dd className="text-right text-zinc-700 tabular">{s.rate === null ? '25% or 35%' : formatRate(s.rate)}</dd>
      </dl>
      <div className="mt-2 border-t border-violet-200/70 pt-2">
        <div className="text-[11px] text-zinc-500">Tax credit if the estimates hold</div>
        <Credit c={s} size="sm" />
      </div>
      <div className="mt-2.5 flex flex-wrap gap-1">
        {estimated.map((k) => (
          <button
            key={k}
            type="button"
            onClick={() => onJumpToField?.(k as FieldKey)}
            className="rounded-full bg-white px-2 py-0.5 text-[11px] font-medium text-violet-700 ring-1 ring-violet-200 ring-inset hover:bg-violet-50"
          >
            {shortLabel(FIELD_LABEL(k))}
          </button>
        ))}
      </div>
      <p className="mt-2 text-[11px] leading-relaxed text-zinc-500">Confirm these in the form to count them in the tax credit.</p>
    </div>
  )
}
