import {
  AlertTriangle,
  ArrowLeft,
  Bot,
  CheckCircle2,
  CircleHelp,
  Cpu,
  Download,
  FileText,
  Info,
  Pencil,
  Plus,
  RefreshCw,
  Sparkles,
  Trash2,
  XCircle,
} from 'lucide-react'
import { useLayoutEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { ConfidenceBadge } from '../components/Provenance'
import { Badge } from '../components/ui/badge'
import { Button } from '../components/ui/button'
import { Card } from '../components/ui/card'
import { api, errorMessage, saveBlob } from '../lib/api'
import { confidenceRank, FIELD_LABEL } from '../lib/fields'
import { formatDate, formatEur, formatRate, relativeTime } from '../lib/format'
import { fieldLabelFor, labels, type Labels } from '../lib/i18n'
import type { StoredDraft } from '../lib/storage'
import { cn } from '../lib/utils'
import type { Confidence, Draft, EligibilityVerdict, RDActivity, TriState } from '../types'
import { COST_FIELDS } from '../types'

export function DraftScreen({
  stored,
  onChange,
  onBack,
  onRegenerate,
  regenerating,
}: {
  stored: StoredDraft
  onChange: (d: Draft) => void
  onBack: () => void
  onRegenerate: () => void
  regenerating: boolean
}) {
  const { draft } = stored
  const L = labels(draft.language)
  const [exporting, setExporting] = useState<null | 'pdf' | 'docx'>(null)

  const doExport = async (format: 'pdf' | 'docx') => {
    setExporting(format)
    try {
      const { blob, filename } = await api.exportDraft(draft, format)
      saveBlob(blob, filename)
      toast.success(`Downloaded ${filename}`)
    } catch (e) {
      toast.error(`${format === 'pdf' ? 'PDF' : 'Word'} export failed`, { description: errorMessage(e) })
    } finally {
      setExporting(null)
    }
  }

  const sections: { id: string; title: string; confidence: Confidence; reason: string }[] = [
    { id: 'sec-summary', title: L.summary, confidence: draft.project_summary.confidence, reason: draft.project_summary.confidence_reason },
    {
      id: 'sec-uncertainty',
      title: L.uncertainty,
      confidence: draft.technical_uncertainty.confidence,
      reason: draft.technical_uncertainty.confidence_reason,
    },
    { id: 'sec-activities', title: L.activities, confidence: draft.rd_activities.confidence, reason: draft.rd_activities.confidence_reason },
    { id: 'sec-costs', title: L.costs, confidence: draft.calculation.confidence, reason: draft.calculation.confidence_reason },
  ]
  const focus = [...sections].sort((a, b) => confidenceRank[a.confidence] - confidenceRank[b.confidence])
  const warnings = draft.notes.filter((n) => n.severity === 'warning').length

  const set = (patch: Partial<Draft>) => onChange({ ...draft, ...patch })
  const setActivity = (i: number, patch: Partial<RDActivity>) =>
    set({ rd_activities: { ...draft.rd_activities, items: draft.rd_activities.items.map((a, j) => (j === i ? { ...a, ...patch } : a)) } })

  return (
    <div className="pb-20">
      {/* Action bar */}
      <div className="sticky top-14 z-20 border-b border-zinc-200/70 bg-zinc-50/85 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-2 px-4 py-3 sm:px-6">
          <Button variant="ghost" onClick={onBack} icon={<ArrowLeft className="size-4" />}>
            Back to form
          </Button>
          <div className="hidden items-center gap-2 text-xs text-zinc-500 md:flex">
            <span className="h-4 w-px bg-zinc-200" />
            <span>Generated {relativeTime(draft.created_at)}</span>
            <Badge tone="neutral" className="uppercase">
              {draft.language}
            </Badge>
            {stored.edited && (
              <Badge tone="brand">
                <Pencil className="size-3" /> Edited · saved
              </Badge>
            )}
          </div>
          <div className="ml-auto flex flex-wrap items-center gap-2">
            <Button variant="secondary" onClick={onRegenerate} loading={regenerating} icon={<RefreshCw className="size-4" />}>
              Regenerate
            </Button>
            <Button
              variant="secondary"
              onClick={() => doExport('docx')}
              loading={exporting === 'docx'}
              disabled={!!exporting}
              icon={<FileText className="size-4 text-sky-600" />}
            >
              Download Word
            </Button>
            <Button
              variant="primary"
              onClick={() => doExport('pdf')}
              loading={exporting === 'pdf'}
              disabled={!!exporting}
              icon={<Download className="size-4" />}
            >
              Download PDF
            </Button>
          </div>
        </div>
      </div>

      <div className="mx-auto grid max-w-7xl gap-6 px-4 pt-6 sm:px-6 xl:grid-cols-[260px_minmax(0,1fr)]">
        {/* Focus overview */}
        <aside className="xl:sticky xl:top-[8.25rem] xl:self-start">
          <Card className="p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold">Focus here</h2>
              <span className="text-[11px] text-zinc-400">by confidence</span>
            </div>
            <ul className="grid gap-1.5 sm:grid-cols-2 xl:grid-cols-1">
              {focus.map((s) => (
                <li key={s.id}>
                  <a
                    href={`#${s.id}`}
                    onClick={(e) => {
                      e.preventDefault()
                      document.getElementById(s.id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
                    }}
                    className="block rounded-lg px-2.5 py-2 ring-1 ring-transparent hover:bg-zinc-50 hover:ring-zinc-200"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <span className="text-[13px] leading-snug font-medium text-zinc-800">{s.title}</span>
                      <span className="shrink-0">
                        <ConfidenceBadge confidence={s.confidence} label={L.confidence[s.confidence]} />
                      </span>
                    </div>
                    <p className="mt-1 line-clamp-3 text-[11px] leading-snug text-zinc-500">{s.reason}</p>
                  </a>
                </li>
              ))}
            </ul>
            {warnings > 0 && (
              <a
                href="#sec-notes"
                onClick={(e) => {
                  e.preventDefault()
                  document.getElementById('sec-notes')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
                }}
                className="mt-3 flex items-center gap-2 rounded-lg bg-amber-50 px-2.5 py-2 text-xs font-medium text-amber-800 ring-1 ring-amber-200 ring-inset hover:bg-amber-100"
              >
                <AlertTriangle className="size-3.5" /> {warnings} warning{warnings === 1 ? '' : 's'} in the consultant notes
              </a>
            )}
            <p className="mt-4 flex items-start gap-1.5 border-t border-zinc-100 pt-3 text-[11px] leading-relaxed text-zinc-500">
              <Pencil className="mt-0.5 size-3 shrink-0" />
              Click any text in the document to edit it. Edits are saved in this browser and used for exports.
            </p>
          </Card>
        </aside>

        {/* Paper */}
        <article className="mx-auto w-full max-w-[840px] rounded-sm bg-white px-6 py-10 shadow-[0_1px_3px_rgba(0,0,0,0.06),0_8px_32px_-8px_rgba(0,0,0,0.12)] ring-1 ring-zinc-900/5 sm:px-14 sm:py-14">
          <header className="border-b border-zinc-200 pb-6">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="text-[11px] font-semibold tracking-[0.14em] text-brand-700 uppercase">{L.docType}</div>
              <div className="text-right text-xs leading-relaxed text-zinc-500">
                <div>
                  {L.generated}: {formatDate(draft.created_at, draft.language)}
                </div>
                <div>
                  {L.claimYear}: {draft.profile.claim_year === 'past' ? L.claimPast : L.claimCurrent}
                </div>
              </div>
            </div>
            <div className="mt-4 text-sm text-zinc-500">
              {L.company}: <span className="font-medium text-zinc-900">{String(draft.profile.company_name.value ?? '—')}</span>
            </div>
            <EditableText
              value={draft.project_title}
              onChange={(v) => set({ project_title: v })}
              ariaLabel={L.projectTitle}
              className="mt-2 text-2xl leading-tight font-semibold tracking-tight text-zinc-900"
            />
            <p className="mt-4 flex gap-2 rounded-md bg-zinc-50 px-3 py-2 text-xs leading-relaxed text-zinc-500 ring-1 ring-zinc-200/70 ring-inset">
              <Bot className="mt-0.5 size-3.5 shrink-0" />
              {L.disclaimer}
            </p>
          </header>

          <DocSection id="sec-summary" n={1} title={L.summary} confidence={draft.project_summary.confidence} reason={draft.project_summary.confidence_reason} L={L}>
            <EditableText
              value={draft.project_summary.content}
              onChange={(v) => set({ project_summary: { ...draft.project_summary, content: v } })}
              ariaLabel={L.summary}
              className="doc-text"
            />
          </DocSection>

          <DocSection
            id="sec-uncertainty"
            n={2}
            title={L.uncertainty}
            confidence={draft.technical_uncertainty.confidence}
            reason={draft.technical_uncertainty.confidence_reason}
            L={L}
          >
            <EditableText
              value={draft.technical_uncertainty.content}
              onChange={(v) => set({ technical_uncertainty: { ...draft.technical_uncertainty, content: v } })}
              ariaLabel={L.uncertainty}
              className="doc-text"
            />
          </DocSection>

          <DocSection id="sec-activities" n={3} title={L.activities} confidence={draft.rd_activities.confidence} reason={draft.rd_activities.confidence_reason} L={L}>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[560px] border-collapse text-left text-sm">
                <thead>
                  <tr className="border-y border-zinc-200 bg-zinc-50 text-[11px] font-semibold tracking-wide text-zinc-500 uppercase">
                    <th className="w-[26%] px-2 py-2">{L.activity}</th>
                    <th className="px-2 py-2">{L.description}</th>
                    <th className="w-[26%] px-2 py-2">{L.mapsTo}</th>
                    <th className="w-8" />
                  </tr>
                </thead>
                <tbody>
                  {draft.rd_activities.items.map((a, i) => (
                    <tr key={i} className="group border-b border-zinc-100 align-top">
                      <td className="px-1 py-1.5">
                        <EditableText value={a.activity} onChange={(v) => setActivity(i, { activity: v })} ariaLabel={L.activity} className="text-sm font-medium" />
                      </td>
                      <td className="px-1 py-1.5">
                        <EditableText value={a.description} onChange={(v) => setActivity(i, { description: v })} ariaLabel={L.description} className="text-sm text-zinc-700" />
                      </td>
                      <td className="px-1 py-1.5">
                        <EditableText value={a.maps_to} onChange={(v) => setActivity(i, { maps_to: v })} ariaLabel={L.mapsTo} className="text-sm text-zinc-600" />
                      </td>
                      <td className="py-2">
                        <button
                          type="button"
                          aria-label="Remove activity"
                          onClick={() => set({ rd_activities: { ...draft.rd_activities, items: draft.rd_activities.items.filter((_, j) => j !== i) } })}
                          className="rounded p-1 text-zinc-300 opacity-0 transition-opacity group-hover:opacity-100 hover:bg-red-50 hover:text-red-600 focus:opacity-100"
                        >
                          <Trash2 className="size-3.5" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <button
              type="button"
              onClick={() =>
                set({ rd_activities: { ...draft.rd_activities, items: [...draft.rd_activities.items, { activity: '', description: '', maps_to: '' }] } })
              }
              className="mt-2 inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-zinc-500 hover:bg-zinc-100 hover:text-zinc-800"
            >
              <Plus className="size-3.5" /> Add activity
            </button>
          </DocSection>

          <DocSection id="sec-costs" n={4} title={L.costs} confidence={draft.calculation.confidence} reason={draft.calculation.confidence_reason} L={L}>
            <CostsTable draft={draft} L={L} />
          </DocSection>

          <DocSection id="sec-eligibility" n={5} title={L.eligibility} L={L}>
            <EligibilityBlock draft={draft} L={L} />
          </DocSection>

          <DocSection id="sec-notes" n={6} title={L.notes} L={L}>
            {draft.notes.length === 0 ? (
              <p className="text-sm text-zinc-500">{L.noNotes}</p>
            ) : (
              <ul className="space-y-2">
                {[...draft.notes]
                  .sort((a, b) => (a.severity === b.severity ? 0 : a.severity === 'warning' ? -1 : 1))
                  .map((n, i) => (
                    <li
                      key={i}
                      className={cn(
                        'flex gap-2.5 rounded-md px-3 py-2 text-sm leading-relaxed',
                        n.severity === 'warning' ? 'bg-amber-50 text-amber-950 ring-1 ring-amber-200/80 ring-inset' : 'bg-zinc-50 text-zinc-700',
                      )}
                    >
                      {n.severity === 'warning' ? (
                        <AlertTriangle className="mt-1 size-3.5 shrink-0 text-amber-600" />
                      ) : (
                        <Info className="mt-1 size-3.5 shrink-0 text-zinc-400" />
                      )}
                      <span className="flex-1">{n.text}</span>
                      <span className="mt-0.5 shrink-0" title={n.origin === 'llm' ? 'Raised by the AI' : 'Raised by system checks'}>
                        {n.origin === 'llm' ? (
                          <Badge tone="violet">
                            <Sparkles className="size-3" /> AI
                          </Badge>
                        ) : (
                          <Badge tone="neutral">
                            <Cpu className="size-3" /> System
                          </Badge>
                        )}
                      </span>
                    </li>
                  ))}
              </ul>
            )}
          </DocSection>
        </article>
      </div>
    </div>
  )
}

function DocSection({
  id,
  n,
  title,
  confidence,
  reason,
  children,
  L,
}: {
  id: string
  n: number
  title: string
  confidence?: Confidence
  reason?: string
  children: React.ReactNode
  L: Labels
}) {
  return (
    <section id={id} className="scroll-mt-36 pt-8">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-[15px] font-semibold text-zinc-900">
          <span className="mr-2 text-zinc-400 tabular">{n}.</span>
          {title}
        </h2>
        {confidence && <ConfidenceBadge confidence={confidence} label={L.confidence[confidence]} />}
      </div>
      {confidence && reason && (
        <p
          className={cn(
            'mb-3 border-l-2 pl-2.5 text-xs leading-relaxed text-zinc-500 print:hidden',
            confidence === 'strong' ? 'border-emerald-300' : confidence === 'weak' ? 'border-red-300' : 'border-amber-300',
          )}
        >
          {reason}
        </p>
      )}
      {children}
    </section>
  )
}

function EditableText({
  value,
  onChange,
  className,
  ariaLabel,
}: {
  value: string
  onChange: (v: string) => void
  className?: string
  ariaLabel: string
}) {
  const ref = useRef<HTMLTextAreaElement>(null)
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    el.style.height = '0px'
    el.style.height = `${el.scrollHeight}px`
  }, [value])
  useLayoutEffect(() => {
    const el = ref.current
    if (!el || typeof ResizeObserver === 'undefined') return
    let w = el.clientWidth
    const ro = new ResizeObserver(() => {
      if (el.clientWidth !== w) {
        w = el.clientWidth
        el.style.height = '0px'
        el.style.height = `${el.scrollHeight}px`
      }
    })
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  return (
    <textarea
      ref={ref}
      aria-label={ariaLabel}
      value={value}
      rows={1}
      placeholder="Click to add text…"
      onChange={(e) => onChange(e.target.value)}
      className={cn(
        '-mx-1.5 block w-[calc(100%+0.75rem)] resize-none overflow-hidden rounded-md bg-transparent px-1.5 py-0.5 text-zinc-800',
        'transition-colors outline-none placeholder:text-zinc-300 hover:bg-brand-50/50 focus:bg-brand-50/40 focus:ring-2 focus:ring-brand-200',
        className === 'doc-text' ? 'text-[15px] leading-7' : className,
      )}
    />
  )
}

const VERDICT: Record<EligibilityVerdict, { cls: string; icon: React.ReactNode }> = {
  eligible: { cls: 'bg-emerald-50 text-emerald-900 ring-emerald-200', icon: <CheckCircle2 className="size-5 text-emerald-600" /> },
  not_eligible: { cls: 'bg-red-50 text-red-900 ring-red-200', icon: <XCircle className="size-5 text-red-600" /> },
  unsure: { cls: 'bg-amber-50 text-amber-900 ring-amber-200', icon: <CircleHelp className="size-5 text-amber-600" /> },
}

function TriIcon({ v }: { v: TriState }) {
  if (v === 'yes') return <CheckCircle2 className="size-4 text-emerald-600" />
  if (v === 'no') return <XCircle className="size-4 text-red-600" />
  return <CircleHelp className="size-4 text-amber-600" />
}

function EligibilityBlock({ draft, L }: { draft: Draft; L: Labels }) {
  const e = draft.eligibility
  const v = VERDICT[e.verdict] ?? VERDICT.unsure
  return (
    <div>
      <div className={cn('flex items-center gap-3 rounded-lg px-4 py-3 ring-1 ring-inset', v.cls)}>
        {v.icon}
        <div>
          <div className="text-[15px] font-semibold">{L.verdict[e.verdict] ?? e.verdict}</div>
          <div className="text-xs opacity-75">{L.eligibilityHint}</div>
        </div>
      </div>
      <div className="mt-3 grid gap-2 sm:grid-cols-2">
        {[
          { label: L.registered, v: e.registered_in_germany },
          { label: L.genuineRd, v: e.genuine_rd },
        ].map((c) => (
          <div key={c.label} className="flex items-center justify-between gap-2 rounded-md border border-zinc-200 px-3 py-2 text-sm">
            <span className="text-zinc-600">{c.label}</span>
            <span className="flex items-center gap-1.5 font-medium text-zinc-900">
              <TriIcon v={c.v} />
              {L.tri[c.v] ?? c.v}
            </span>
          </div>
        ))}
      </div>
      {e.reasoning && (
        <div className="mt-3">
          <div className="text-[11px] font-semibold tracking-wide text-zinc-500 uppercase">{L.reasoning}</div>
          <p className="mt-1 text-[15px] leading-7 text-zinc-800">{e.reasoning}</p>
        </div>
      )}
    </div>
  )
}

function CostsTable({ draft, L }: { draft: Draft; L: Labels }) {
  const c = draft.calculation
  const lang = draft.language
  const eur = (n: number | null) => formatEur(n, lang)
  const label = (k: string) => fieldLabelFor(lang, k, FIELD_LABEL)
  const missingCost = c.missing_inputs.filter((k) => (COST_FIELDS as readonly string[]).includes(k))
  const rows: { label: string; value: string; strong?: boolean; muted?: boolean }[] = [
    { label: L.personnel, value: eur(c.personnel_costs) },
    { label: L.contractors, value: eur(c.contractor_costs), muted: true },
    { label: L.contractorsEligible, value: eur(c.contractor_eligible) },
    { label: L.depreciation, value: eur(c.depreciation) },
    ...(c.cap_applied
      ? [
          { label: L.eligibleBeforeCap, value: eur(c.eligible_before_cap) },
          { label: L.cap, value: `${eur(c.cap)} — ${L.capApplied}` },
        ]
      : []),
    { label: L.eligible, value: eur(c.eligible_costs), strong: true },
    {
      label: L.smeStatus,
      value: c.sme_status === 'sme' ? L.sme : c.sme_status === 'not_sme' ? L.notSme : L.unknown,
    },
    { label: L.rate, value: c.rate === null ? '25% / 35%' : formatRate(c.rate) },
  ]

  return (
    <div>
      <table className="w-full border-collapse text-sm">
        <tbody>
          {rows.map((r) => (
            <tr key={r.label} className={cn('border-b border-zinc-100', r.strong && 'border-zinc-300')}>
              <td className={cn('py-2 pr-4', r.strong ? 'font-semibold text-zinc-900' : 'text-zinc-600', r.muted && 'text-zinc-400')}>{r.label}</td>
              <td className={cn('py-2 text-right tabular', r.strong ? 'font-semibold text-zinc-900' : 'text-zinc-800', r.muted && 'text-zinc-400')}>
                {r.value}
              </td>
            </tr>
          ))}
          {c.tax_credit !== null ? (
            <tr className="bg-brand-50/60">
              <td className="px-2 py-3 font-semibold text-zinc-900">{L.credit}</td>
              <td className="px-2 py-3 text-right text-base font-semibold text-zinc-900 tabular">{eur(c.tax_credit)}</td>
            </tr>
          ) : (
            <>
              <tr className="bg-brand-50/60">
                <td className="px-2 pt-3 pb-1 font-semibold text-zinc-900">
                  {L.credit} <span className="font-normal text-zinc-500">{L.ifSme}</span>
                </td>
                <td className="px-2 pt-3 pb-1 text-right font-semibold tabular">{eur(c.tax_credit_if_sme)}</td>
              </tr>
              <tr className="bg-brand-50/60">
                <td className="px-2 pt-1 pb-3 font-semibold text-zinc-900">
                  {L.credit} <span className="font-normal text-zinc-500">{L.ifNotSme}</span>
                </td>
                <td className="px-2 pt-1 pb-3 text-right font-semibold tabular">{eur(c.tax_credit_if_not_sme)}</td>
              </tr>
            </>
          )}
        </tbody>
      </table>
      <p className="mt-2 text-xs text-zinc-500 italic">{L.formula}</p>
      {missingCost.length > 0 && (
        <p className="mt-3 flex gap-2 rounded-md bg-amber-50 px-3 py-2 text-[13px] text-amber-900 ring-1 ring-amber-200/80 ring-inset">
          <AlertTriangle className="mt-0.5 size-3.5 shrink-0 text-amber-600" />
          <span>
            {L.missingWarning} {missingCost.map(label).join(', ')}
          </span>
        </p>
      )}
      {c.estimated_inputs.length > 0 && (
        <p className="mt-2 flex gap-2 rounded-md bg-violet-50 px-3 py-2 text-[13px] text-violet-900">
          <Sparkles className="mt-0.5 size-3.5 shrink-0" />
          <span>
            {L.estimatedInputs} {c.estimated_inputs.map(label).join(', ')}
          </span>
        </p>
      )}
      {c.warnings.map((w) => (
        <p key={w} className="mt-2 flex gap-2 text-[13px] text-zinc-600">
          <Info className="mt-0.5 size-3.5 shrink-0 text-zinc-400" /> {w}
        </p>
      ))}
    </div>
  )
}
