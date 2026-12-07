// The in-app rendering of a Draft. Follows docs/DOCUMENT_DESIGN.md: serif body, sans headings,
// numbered sections with hairline rules, one margin note per scored section (review copy only),
// and the review appendix on a separate sheet. Text sections and activity rows are editable in place.
import { AlertTriangle, ChevronDown, Plus, X } from 'lucide-react'
import type { ReactNode } from 'react'
import { useLayoutEffect, useRef, useState } from 'react'
import { FIELD_LABEL, isMissing, shortLabel } from '../lib/fields'
import { formatDate, formatEur, formatNumber, formatPctLang, quoteExcerpt } from '../lib/format'
import { fieldLabelFor, labels, type Labels } from '../lib/i18n'
import { cn } from '../lib/utils'
import type { Confidence, CostCalculation, Draft, EligibilityVerdict, ExportMode, FieldKey, RDActivity } from '../types'
import { COST_FIELDS, FIELD_KEYS } from '../types'
import { CONF_DOT, missingCostInputs } from '../lib/draft'

// Margin column from 1100px (literal `min-[1100px]:` classes so Tailwind can see them);
// below that the note collapses under the heading.

const VERDICT_DOT: Record<EligibilityVerdict, string> = {
  eligible: 'bg-emerald-500',
  not_eligible: 'bg-red-500',
  unsure: 'bg-amber-500',
}

export function DraftDocument({ draft, mode, onChange }: { draft: Draft; mode: ExportMode; onChange: (d: Draft) => void }) {
  const L = labels(draft.language)
  const review = mode === 'review'
  const set = (patch: Partial<Draft>) => onChange({ ...draft, ...patch })
  const lang = draft.language
  const company = isMissing(draft.profile.company_name) ? null : String(draft.profile.company_name.value)
  const claimYear = isMissing(draft.profile.claim_year) ? null : String(draft.profile.claim_year.value)
  const meta = [company, claimYear ? L.claimYearMeta(claimYear) : L.claimYearUnknown, formatDate(draft.created_at, lang)].filter(Boolean)
  const assessment = draft.kind === 'assessment'
  const showRdCallout = review && !assessment && draft.eligibility.genuine_rd === 'unsure'

  return (
    <div className="space-y-6">
      <article
        className={cn(
          'mx-auto w-full max-w-[46rem] rounded-[3px] bg-white px-6 pt-12 pb-8 shadow-[0_1px_2px_rgba(0,0,0,0.05),0_12px_40px_-12px_rgba(0,0,0,0.14)] ring-1 ring-zinc-900/[0.06] sm:px-14 sm:pt-16',
          review && 'min-[1100px]:max-w-[61rem]',
        )}
      >
        <header className={cn(review && 'min-[1100px]:pr-[15.5rem]')}>
          <div className="text-[11px] font-semibold tracking-[0.14em] text-zinc-500 uppercase">
            {assessment ? L.docTypeAssessment : L.docType}
          </div>
          <EditableText
            value={draft.project_title}
            onChange={(v) => set({ project_title: v })}
            ariaLabel={L.projectTitle}
            className="mt-2.5 text-[27px] leading-[1.2] font-semibold tracking-[-0.015em] text-zinc-950"
          />
          <div className="mt-2.5 text-[13px] text-zinc-500">{meta.join(' · ')}</div>
          {showRdCallout && (
            <p className="mt-6 border-l-2 border-amber-400 bg-amber-50/70 py-2 pr-3 pl-3 text-[13px] leading-relaxed text-amber-950">
              <span className="font-semibold">{L.rdUncertain}</span> — {L.rdUncertainText}{' '}
              <a href="#sec-eligibility" onClick={scrollTo('sec-eligibility')} className="font-medium underline decoration-amber-400 underline-offset-2 hover:decoration-amber-700">
                {L.seeReview}
              </a>
            </p>
          )}
        </header>

        <div className="mt-11">
          <Section id="sec-summary" n={1} title={L.summary} first review={review} note={assessment ? undefined : <SectionNote L={L} confidence={draft.project_summary.confidence} reason={draft.project_summary.confidence_reason} />}>
            <EditableText
              value={draft.project_summary.content}
              onChange={(v) => set({ project_summary: { ...draft.project_summary, content: v } })}
              ariaLabel={L.summary}
              prose
            />
          </Section>

          {assessment && draft.assessment ? (
            <AssessmentSections draft={draft} assessment={draft.assessment} set={set} L={L} review={review} />
          ) : (
            <ClaimSections draft={draft} set={set} L={L} review={review} />
          )}
        </div>

        <footer className="mt-16 border-t border-zinc-200 pt-3.5 text-[11.5px] text-zinc-400">{L.footer}</footer>
      </article>

      {review && <ReviewAppendix draft={draft} L={L} set={set} />}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Claim / assessment bodies
// ---------------------------------------------------------------------------

type SetDraft = (patch: Partial<Draft>) => void

function ClaimSections({ draft, set, L, review }: { draft: Draft; set: SetDraft; L: Labels; review: boolean }) {
  const tu = draft.technical_uncertainty
  const acts = draft.rd_activities
  const calc = draft.calculation
  const setActivity = (i: number, patch: Partial<RDActivity>) =>
    acts && set({ rd_activities: { ...acts, items: acts.items.map((a, j) => (j === i ? { ...a, ...patch } : a)) } })

  return (
    <>
      {tu && (
        <Section id="sec-uncertainty" n={2} title={L.uncertainty} review={review} note={<SectionNote L={L} confidence={tu.confidence} reason={tu.confidence_reason} />}>
          <EditableText value={tu.content} onChange={(v) => set({ technical_uncertainty: { ...tu, content: v } })} ariaLabel={L.uncertainty} prose />
        </Section>
      )}

      {acts && (
        <Section id="sec-activities" n={3} title={L.activities} review={review} note={<SectionNote L={L} confidence={acts.confidence} reason={acts.confidence_reason} />}>
          {acts.items.length === 0 ? (
            <p className="doc-serif text-[16px] leading-[1.65] text-zinc-500 italic">{L.noActivities}</p>
          ) : (
            <div className="-mx-1 overflow-x-auto px-1">
              <table className="w-full min-w-[34rem] border-collapse text-left">
                <thead>
                  <tr className="border-b border-zinc-300 text-[11.5px] font-semibold text-zinc-500">
                    <th className="w-[29%] py-2 pr-4 font-semibold">{L.activity}</th>
                    <th className="py-2 pr-4 font-semibold">{L.description}</th>
                    <th className="w-[25%] py-2 font-semibold">{L.mapsTo}</th>
                    <th className="w-6" aria-hidden />
                  </tr>
                </thead>
                <tbody>
                  {acts.items.map((a, i) => (
                    <tr key={i} className="group/row border-b border-zinc-200/80 align-top last:border-zinc-300">
                      <td className="py-2.5 pr-4">
                        <EditableText value={a.activity} onChange={(v) => setActivity(i, { activity: v })} ariaLabel={L.activity} className="text-[14px] leading-snug font-medium text-zinc-900" />
                      </td>
                      <td className="py-2.5 pr-4">
                        <EditableText value={a.description} onChange={(v) => setActivity(i, { description: v })} ariaLabel={L.description} className="doc-serif text-[15px] leading-[1.55] text-zinc-800" />
                      </td>
                      <td className="py-2.5">
                        <EditableText value={a.maps_to} onChange={(v) => setActivity(i, { maps_to: v })} ariaLabel={L.mapsTo} className="doc-serif text-[14px] leading-[1.5] text-zinc-600" />
                      </td>
                      <td className="py-2.5 pl-1">
                        <RemoveButton label="Remove activity" onClick={() => set({ rd_activities: { ...acts, items: acts.items.filter((_, j) => j !== i) } })} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {review && (
            <AddButton onClick={() => set({ rd_activities: { ...acts, items: [...acts.items, { activity: '', description: '', maps_to: '' }] } })}>Add activity</AddButton>
          )}
        </Section>
      )}

      {calc && (
        <Section
          id="sec-costs"
          n={4}
          title={L.costs}
          review={review}
          note={<SectionNote L={L} confidence={calc.confidence} reason={calc.confidence_reason} extra={costRemarks(calc, L, draft.language)} />}
        >
          <CostsTable calc={calc} L={L} lang={draft.language} review={review} />
        </Section>
      )}
    </>
  )
}

function AssessmentSections({
  draft,
  assessment,
  set,
  L,
  review,
}: {
  draft: Draft
  assessment: NonNullable<Draft['assessment']>
  set: SetDraft
  L: Labels
  review: boolean
}) {
  const setA = (patch: Partial<NonNullable<Draft['assessment']>>) => set({ assessment: { ...assessment, ...patch } })
  const points = assessment.what_would_change
  const notRegistered = draft.eligibility.registered_in_germany === 'no'
  return (
    <>
      <Section id="sec-assessment" n={2} title={L.assessment} review={review}>
        <EditableText value={assessment.why_not_rd} onChange={(v) => setA({ why_not_rd: v })} ariaLabel={L.assessment} prose />
        {notRegistered && draft.eligibility.reasoning && (
          <EditableText
            value={draft.eligibility.reasoning}
            onChange={(v) => set({ eligibility: { ...draft.eligibility, reasoning: v } })}
            ariaLabel={L.eligibility}
            prose
            className="mt-4"
          />
        )}
      </Section>

      <Section id="sec-change" n={3} title={L.whatWouldChange} review={review}>
        {points.length === 0 ? (
          <p className="doc-serif text-[16px] leading-[1.65] text-zinc-500 italic">{L.noChangePoints}</p>
        ) : (
          <ul className="space-y-1.5">
            {points.map((p, i) => (
              <li key={i} className="group/row flex items-start gap-3">
                <span className="mt-[0.8rem] size-[5px] shrink-0 rounded-full bg-zinc-400" aria-hidden />
                <EditableText
                  value={p}
                  onChange={(v) => setA({ what_would_change: points.map((x, j) => (j === i ? v : x)) })}
                  ariaLabel={`${L.whatWouldChange} ${i + 1}`}
                  prose
                  className="flex-1"
                />
                <RemoveButton label="Remove point" onClick={() => setA({ what_would_change: points.filter((_, j) => j !== i) })} className="mt-1.5" />
              </li>
            ))}
          </ul>
        )}
        {review && <AddButton onClick={() => setA({ what_would_change: [...points, ''] })}>Add point</AddButton>}
      </Section>
    </>
  )
}

// ---------------------------------------------------------------------------
// Costs
// ---------------------------------------------------------------------------

function creditText(s: { tax_credit: number | null; tax_credit_if_sme: number; tax_credit_if_not_sme: number }, L: Labels, lang: Draft['language']) {
  return s.tax_credit !== null
    ? formatEur(s.tax_credit, lang)
    : `${formatEur(s.tax_credit_if_sme, lang)} (${L.ifSmeShort}) / ${formatEur(s.tax_credit_if_not_sme, lang)} (${L.ifNotSmeShort})`
}

/** Review-only remarks for the costs margin note. */
function costRemarks(c: CostCalculation, L: Labels, lang: Draft['language']): string[] {
  const label = (k: string) => shortLabel(fieldLabelFor(lang, k, FIELD_LABEL))
  const out: string[] = []
  if (c.estimated_inputs.length) {
    let s = L.excludesEstimates(c.estimated_inputs.length, c.estimated_inputs.map(label).join(', '))
    if (c.scenario) s += ` ${L.scenarioCredit(creditText(c.scenario, L, lang))}`
    out.push(s)
  }
  const missingCost = missingCostInputs(c)
  if (missingCost.length) out.push(L.missingCounted(missingCost.map(label).join(', ')))
  const missingSize = c.missing_inputs.filter((k) => !(COST_FIELDS as readonly string[]).includes(k))
  if (c.sme_status === 'unknown' && missingSize.length) out.push(L.smeUnknown(missingSize.map(label).join(', ')))
  return out
}

function CostsTable({ calc: c, L, lang, review }: { calc: CostCalculation; L: Labels; lang: Draft['language']; review: boolean }) {
  const eur = (n: number) => formatEur(n, lang)
  const tag = (k: FieldKey): string | null =>
    !review ? null : c.estimated_inputs.includes(k) ? L.tagEstimate : c.missing_inputs.includes(k) ? L.tagMissing : null
  type Row = { label: string; value: string; tag?: string | null; total?: boolean; big?: boolean }
  const rows: Row[] = [
    { label: L.personnel, value: eur(c.personnel_costs), tag: tag('personnel_costs_eur') },
    {
      label: c.contractor_costs > 0 ? L.contractorsOf(eur(c.contractor_costs)) : L.contractors,
      value: eur(c.contractor_eligible),
      tag: tag('contractor_costs_eur'),
    },
    { label: L.depreciation, value: eur(c.depreciation), tag: tag('depreciation_eur') },
    ...(c.cap_applied
      ? [
          { label: L.eligibleBeforeCap, value: eur(c.eligible_before_cap), total: true },
          { label: L.capRow, value: eur(c.cap) },
        ]
      : []),
    { label: L.eligible, value: eur(c.eligible_costs), total: !c.cap_applied, big: c.cap_applied },
    {
      label: c.sme_status === 'sme' ? L.rateSme : c.sme_status === 'not_sme' ? L.rateNotSme : L.rateUnknown,
      value: c.rate === null ? `${formatPctLang(0.25, lang)} / ${formatPctLang(0.35, lang)}` : formatPctLang(c.rate, lang),
    },
    ...(c.tax_credit !== null
      ? [{ label: L.credit, value: eur(c.tax_credit), total: true, big: true }]
      : [
          { label: L.creditIfSme, value: eur(c.tax_credit_if_sme), total: true, big: true },
          { label: L.creditIfNotSme, value: eur(c.tax_credit_if_not_sme), big: true },
        ]),
  ]
  return (
    <div>
      <table className="doc-serif w-full border-collapse text-[15.5px]">
        <tbody>
          {rows.map((r) => (
            <tr key={r.label} className={cn('border-zinc-300', r.total && 'border-t')}>
              <td className={cn('py-[0.4rem] pr-6 align-baseline', r.big ? 'font-semibold text-zinc-950' : 'text-zinc-700')}>
                {r.label}
                {r.tag && (
                  <span className={cn('ml-2 font-sans text-[11px] font-medium whitespace-nowrap', r.tag === L.tagMissing ? 'text-amber-700' : 'text-violet-700')}>
                    {r.tag}
                  </span>
                )}
              </td>
              <td className={cn('py-[0.4rem] text-right align-baseline whitespace-nowrap tabular', r.big ? 'font-semibold text-zinc-950' : 'text-zinc-800')}>{r.value}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-3 text-[12px] leading-relaxed text-zinc-500">{L.formula}</p>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Review appendix
// ---------------------------------------------------------------------------

function ReviewAppendix({ draft, L, set }: { draft: Draft; L: Labels; set: SetDraft }) {
  const e = draft.eligibility
  const claim = draft.kind === 'claim'
  const notes = [...draft.notes].sort((a, b) => (a.severity === b.severity ? 0 : a.severity === 'warning' ? -1 : 1))

  return (
    <section
      aria-label={L.appendixTitle}
      className="mx-auto w-full max-w-[46rem] rounded-[3px] bg-[#fcfcfb] px-6 pt-10 pb-12 ring-1 ring-zinc-900/[0.07] sm:px-14 min-[1100px]:max-w-[61rem]"
    >
      <div className="flex items-center gap-3 text-[11px] font-semibold tracking-[0.14em] text-zinc-500 uppercase">
        {L.appendixTitle}
        <span className="h-px flex-1 bg-zinc-200" />
      </div>

      {/* Same measure as the main text column; the appendix has no margin notes. */}
      <div className="mt-8 min-[1100px]:pr-[15.5rem]">
        {claim && (
          <Section id="sec-eligibility" n="A" title={L.eligibility} first review={false}>
            <div className="flex items-center gap-2 text-[15px] font-semibold text-zinc-900">
              <span className={cn('size-2 rounded-full', VERDICT_DOT[e.verdict] ?? VERDICT_DOT.unsure)} />
              {L.verdict[e.verdict] ?? e.verdict}
            </div>
            <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-8 gap-y-1 text-[14px]">
              <dt className="text-zinc-500">{L.registered}</dt>
              <dd className="text-zinc-900">{L.tri[e.registered_in_germany] ?? e.registered_in_germany}</dd>
              <dt className="text-zinc-500">{L.genuineRd}</dt>
              <dd className="text-zinc-900">{L.tri[e.genuine_rd] ?? e.genuine_rd}</dd>
            </dl>
            {e.reasoning && (
              <EditableText
                value={e.reasoning}
                onChange={(v) => set({ eligibility: { ...e, reasoning: v } })}
                ariaLabel={L.eligibility}
                prose
                className="mt-3"
              />
            )}
          </Section>
        )}

        <Section id="sec-notes" n={claim ? 'B' : 'A'} title={L.notes} first={!claim} review={false}>
          {notes.length === 0 ? (
            <p className="text-[14px] text-zinc-500">{L.noNotes}</p>
          ) : (
            <ul className="divide-y divide-zinc-200/70 border-y border-zinc-200/70">
              {notes.map((note, i) => (
                <li key={i} className="flex items-start gap-3 py-2.5 text-[14px] leading-relaxed">
                  {note.severity === 'warning' ? (
                    <AlertTriangle className="mt-[0.2rem] size-3.5 shrink-0 text-amber-600" aria-label="Warning" />
                  ) : (
                    <span className="mt-[0.55rem] ml-[0.3rem] mr-[0.3rem] size-1 shrink-0 rounded-full bg-zinc-400" aria-hidden />
                  )}
                  <span className={cn('flex-1', note.severity === 'warning' ? 'text-zinc-900' : 'text-zinc-700')}>{note.text}</span>
                  <span className="mt-[0.2rem] shrink-0 text-[10.5px] font-medium tracking-wide text-zinc-400 uppercase">
                    {note.origin === 'llm' ? L.originAi : L.originSystem}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Section>

        <Section id="sec-inputs" n={claim ? 'C' : 'B'} title={L.inputData} review={false}>
          <InputData draft={draft} L={L} />
        </Section>
      </div>
    </section>
  )
}

function InputData({ draft, L }: { draft: Draft; L: Labels }) {
  const [open, setOpen] = useState(false)
  const lang = draft.language
  const p = draft.profile
  const value = (k: FieldKey) => {
    const f = p[k]
    if (isMissing(f)) return '—'
    if (typeof f.value === 'boolean') return f.value ? L.yes : L.no
    if (typeof f.value === 'number') {
      if (k === 'claim_year') return String(f.value)
      if (k.endsWith('_eur')) return formatEur(f.value, lang)
      if (k.endsWith('_pct')) return formatPctLang(f.value / 100, lang)
      return formatNumber(f.value)
    }
    return String(f.value)
  }
  return (
    <div>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="inline-flex items-center gap-1.5 rounded-md text-[13px] font-medium text-zinc-600 hover:text-zinc-900"
      >
        <ChevronDown className={cn('size-3.5 transition-transform', open && 'rotate-180')} />
        {open ? L.hideInputs : L.showInputs(FIELD_KEYS.length)}
      </button>
      {open && (
        <table className="mt-3 w-full border-collapse text-left text-[13px]">
          <tbody>
            {FIELD_KEYS.map((k) => {
              const f = p[k]
              const src = isMissing(f) ? 'missing' : (f.source ?? 'user')
              return (
                <tr key={k} className="border-b border-zinc-200/70 align-top">
                  <td className="w-[36%] py-2 pr-4 text-zinc-500">{fieldLabelFor(lang, k, FIELD_LABEL)}</td>
                  <td className={cn('py-2 pr-4 whitespace-pre-line text-zinc-900', k === 'project_description' && 'doc-serif text-[14px] leading-relaxed')}>
                    {value(k)}
                    {src === 'extracted' && f.source_excerpt && (
                      <div className="doc-serif mt-0.5 text-[12.5px] leading-snug text-zinc-500 italic" title={L.sourceQuote}>
                        {quoteExcerpt(f.source_excerpt)}
                      </div>
                    )}
                    {(src === 'estimated' || src === 'extracted') && f.estimate_note && (
                      <div className="mt-0.5 text-[12px] text-zinc-500">{f.estimate_note}</div>
                    )}
                  </td>
                  <td
                    className={cn(
                      'w-[22%] py-2 text-right text-[12px] whitespace-nowrap',
                      src === 'estimated' ? 'text-violet-700' : src === 'missing' ? 'text-amber-700' : 'text-zinc-400',
                    )}
                  >
                    {L.source[src]}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Building blocks
// ---------------------------------------------------------------------------

function scrollTo(id: string) {
  return (e: React.MouseEvent) => {
    e.preventDefault()
    document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
}

function Section({
  id,
  n,
  title,
  first,
  review,
  note,
  children,
}: {
  id: string
  n: number | string
  title: string
  first?: boolean
  review: boolean
  note?: ReactNode
  children: ReactNode
}) {
  const withNote = review && note
  return (
    <section
      id={id}
      className={cn(
        'scroll-mt-40',
        !first && 'mt-10 border-t border-zinc-200 pt-7',
        review && 'min-[1100px]:grid min-[1100px]:grid-cols-[minmax(0,1fr)_13rem] min-[1100px]:gap-x-10',
      )}
    >
      <div className="min-w-0">
        <h2 className="flex items-baseline gap-3 text-[16px] leading-snug font-semibold text-zinc-950">
          <span className="w-4 shrink-0 font-medium text-zinc-400 tabular">{n}</span>
          <span>{title}</span>
        </h2>
        {withNote && <div className="mt-1.5 pl-7 min-[1100px]:hidden">{note}</div>}
        <div className="mt-3 pl-7">{children}</div>
      </div>
      {withNote && (
        <aside className="hidden min-[1100px]:block">
          {note}
        </aside>
      )}
    </section>
  )
}

/**
 * One combined review note per section: confidence dot + level + reason, then any section-specific
 * remarks. In the margin column it is shown in full; under the heading (narrow screens) it collapses
 * to one line that expands on click.
 */
function SectionNote({ L, confidence, reason, extra = [] }: { L: Labels; confidence: Confidence; reason: string; extra?: string[] }) {
  const [open, setOpen] = useState(false)
  const head = (
    <span className="inline-flex items-center gap-1.5 font-medium whitespace-nowrap text-zinc-700">
      <span className={cn('size-1.5 shrink-0 rounded-full', CONF_DOT[confidence] ?? CONF_DOT.needs_review)} />
      {L.confidence[confidence] ?? confidence}
    </span>
  )
  return (
    <>
      {/* Margin version */}
      <div className="hidden text-[12.5px] leading-[1.45] text-zinc-500 [aside_&]:block">
        {head}
        {reason && <p className="mt-1">{reason}</p>}
        {extra.map((x) => (
          <p key={x} className="mt-2 border-t border-zinc-200/80 pt-2">
            {x}
          </p>
        ))}
      </div>
      {/* Compact version under the heading */}
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-full min-w-0 items-baseline gap-1.5 text-left text-[12.5px] leading-[1.45] text-zinc-500 hover:text-zinc-700 [aside_&]:hidden"
      >
        {head}
        <span className={cn('min-w-0', !open && 'truncate')}>
          {[reason, ...extra].filter(Boolean).map((x, i) => (
            <span key={i}>
              {i === 0 ? '— ' : ' · '}
              {x}
            </span>
          ))}
        </span>
      </button>
    </>
  )
}

function AddButton({ onClick, children }: { onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="mt-2 -ml-1.5 inline-flex items-center gap-1 rounded-md px-1.5 py-1 text-[12px] font-medium text-zinc-400 transition-colors hover:bg-zinc-100 hover:text-zinc-700"
    >
      <Plus className="size-3.5" /> {children}
    </button>
  )
}

function RemoveButton({ onClick, label, className }: { onClick: () => void; label: string; className?: string }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={onClick}
      className={cn(
        'rounded p-0.5 text-zinc-300 opacity-0 transition-opacity group-hover/row:opacity-100 hover:bg-red-50 hover:text-red-600 focus:opacity-100',
        className,
      )}
    >
      <X className="size-3.5" />
    </button>
  )
}

/** Auto-growing textarea that reads as document text; a faint outline on hover signals it is editable. */
function EditableText({
  value,
  onChange,
  className,
  ariaLabel,
  prose,
}: {
  value: string
  onChange: (v: string) => void
  className?: string
  ariaLabel: string
  prose?: boolean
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
    if (!el) return
    const fit = () => {
      el.style.height = '0px'
      el.style.height = `${el.scrollHeight}px`
    }
    // Re-measure when the width changes and once the web fonts have loaded (they change line wrapping).
    let w = el.clientWidth
    const ro =
      typeof ResizeObserver === 'undefined'
        ? null
        : new ResizeObserver(() => {
            if (el.clientWidth !== w) {
              w = el.clientWidth
              fit()
            }
          })
    ro?.observe(el)
    let alive = true
    document.fonts?.ready.then(() => alive && fit())
    document.fonts?.addEventListener?.('loadingdone', fit)
    return () => {
      alive = false
      ro?.disconnect()
      document.fonts?.removeEventListener?.('loadingdone', fit)
    }
  }, [])
  return (
    <textarea
      ref={ref}
      aria-label={ariaLabel}
      value={value}
      rows={1}
      placeholder="Click to add text…"
      spellCheck
      onChange={(e) => onChange(e.target.value)}
      className={cn(
        '-mx-1.5 -my-0.5 block w-[calc(100%+0.75rem)] resize-none overflow-hidden rounded-[3px] bg-transparent px-1.5 py-0.5',
        'ring-1 ring-transparent transition-[box-shadow,background-color] duration-150 outline-none placeholder:text-zinc-300 placeholder:italic',
        'hover:ring-zinc-200 focus:bg-brand-50/30 focus:ring-brand-300',
        prose && 'doc-serif text-[16.5px] leading-[1.65] text-zinc-800',
        className,
      )}
    />
  )
}
