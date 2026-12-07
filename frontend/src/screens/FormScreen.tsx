import { ArrowRight, CheckCheck, CircleCheck, CircleDashed, FileUp, Languages, Sparkles, Wand2 } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { toast } from 'sonner'
import { CalcPanel } from '../components/CalcPanel'
import { FieldInput } from '../components/FieldInput'
import { UploadZone } from '../components/UploadZone'
import { Button } from '../components/ui/button'
import { Card } from '../components/ui/card'
import { useConfirm } from '../components/ui/confirm'
import { Modal } from '../components/ui/dialog'
import { Segmented } from '../components/ui/segmented'
import { Tooltip } from '../components/ui/tooltip'
import { ErrorList } from '../components/ErrorList'
import { api } from '../lib/api'
import { confirmFields, emptyField, estimatedFields, FIELD_LABEL, FIELD_SPECS, FORM_SECTIONS, isMissing, missingFields, numValue, userField } from '../lib/fields'
import { cn } from '../lib/utils'
import type { ClaimYearStatus, CompanyProfile, CostCalculation, ExtractResponse, FieldKey, FieldPrimitive, Language } from '../types'
import { CALC_FIELDS, FIELD_KEYS } from '../types'

const WIDE: FieldKey[] = ['company_activity', 'project_description']

const CLAIM_YEAR_TONE: Record<ClaimYearStatus, 'error' | 'warning' | 'info' | null> = {
  ok: null,
  out_of_window: 'error',
  missing: 'warning',
  past: 'info',
  future: 'info',
}

function useLiveCalculation(profile: CompanyProfile) {
  const [result, setResult] = useState<{ calc: CostCalculation; year: FieldPrimitive } | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const key = JSON.stringify(profile)

  useEffect(() => {
    const ctrl = new AbortController()
    const t = window.setTimeout(() => {
      setLoading(true)
      const inputs = JSON.parse(key) as CompanyProfile
      api
        .calculate(inputs, ctrl.signal)
        .then((c) => {
          if (ctrl.signal.aborted) return
          setResult({ calc: c, year: inputs.claim_year.value })
          setError(null)
        })
        .catch((e) => {
          if (!ctrl.signal.aborted) setError(e)
        })
        .finally(() => {
          if (!ctrl.signal.aborted) setLoading(false)
        })
    }, 300)
    return () => {
      window.clearTimeout(t)
      ctrl.abort()
    }
  }, [key])

  return {
    calc: result?.calc ?? null,
    yearCheck: result?.year === profile.claim_year.value ? result.calc : null,
    loading,
    error,
  }
}

export function FormScreen({
  profile,
  onProfileChange,
  language,
  onLanguageChange,
  onGenerate,
  generating,
}: {
  profile: CompanyProfile
  onProfileChange: (updater: (p: CompanyProfile) => CompanyProfile) => void
  language: Language
  onLanguageChange: (l: Language) => void
  onGenerate: () => void
  generating: boolean
}) {
  const confirm = useConfirm()
  const { calc, yearCheck, loading: calcLoading, error: calcError } = useLiveCalculation(profile)
  const [yearError, setYearError] = useState<string | null>(null)
  const [highlight, setHighlight] = useState<Set<string>>(new Set())
  const [fillOpen, setFillOpen] = useState(false)
  const [fillFiles, setFillFiles] = useState<File[]>([])
  const [fillText, setFillText] = useState('')
  const [busy, setBusy] = useState<null | 'extract' | 'estimate'>(null)
  const highlightTimer = useRef<number | undefined>(undefined)

  const missing = useMemo(() => missingFields(profile), [profile])
  const estimated = useMemo(() => estimatedFields(profile), [profile])
  const filled = FIELD_KEYS.length - missing.length
  const noDescription = isMissing(profile.project_description)

  const setField = (k: FieldKey, value: FieldPrimitive) =>
    onProfileChange((p) => ({
      ...p,
      // Editing by hand => source "user", note and source excerpt cleared. Clearing => value/source null.
      [k]: value === null ? emptyField() : userField(value),
    }))

  const confirmEstimate = (k: FieldKey) => onProfileChange((p) => confirmFields(p, [k]))

  const confirmAllEstimates = async () => {
    const keys = estimated
    const ok = await confirm({
      title: `Confirm ${keys.length} AI estimate${keys.length === 1 ? '' : 's'}?`,
      description: (
        <div className="space-y-2">
          <p>Each value will be treated as your own input: the AI note is removed and the value counts toward the tax credit.</p>
          <ul className="list-disc pl-5 text-zinc-700">
            {keys.map((k) => (
              <li key={k}>{FIELD_LABEL(k)}</li>
            ))}
          </ul>
          <p>Only confirm values you have checked with the client.</p>
        </div>
      ),
      confirmLabel: `Confirm ${keys.length === 1 ? 'estimate' : 'all estimates'}`,
    })
    if (!ok) return
    onProfileChange((p) => confirmFields(p, keys))
    toast.success(`Confirmed ${keys.length} estimate${keys.length === 1 ? '' : 's'}`)
  }

  const applyFilled = (resp: ExtractResponse) => {
    const keys = resp.filled_fields.filter((k): k is FieldKey => (FIELD_KEYS as readonly string[]).includes(k))
    // Apply only the fields the backend reports as filled, onto the *latest* profile.
    onProfileChange((p) => {
      const next = { ...p }
      for (const k of keys) if (isMissing(p[k])) next[k] = resp.profile[k]
      return next
    })
    setHighlight(new Set(keys))
    window.clearTimeout(highlightTimer.current)
    highlightTimer.current = window.setTimeout(() => setHighlight(new Set()), 2600)
    return keys
  }

  const scrollToField = (k: string) => {
    const el = document.querySelector<HTMLElement>(`[data-field="${k}"]`)
    if (!el) return
    el.scrollIntoView({ behavior: 'smooth', block: 'center' })
    window.setTimeout(() => el.querySelector<HTMLElement>('input, textarea, button')?.focus({ preventScroll: true }), 350)
  }

  const runFill = async () => {
    setBusy('extract')
    try {
      const resp = await api.extract({ files: fillFiles, text: fillText, profile })
      const keys = applyFilled(resp)
      setFillOpen(false)
      setFillFiles([])
      setFillText('')
      if (keys.length) toast.success(`Filled ${keys.length} missing field${keys.length === 1 ? '' : 's'} from the document`, { description: keys.map(FIELD_LABEL).join(', ') })
      else toast.info('No additional information found', { description: 'The document did not contain values for the missing fields.' })
    } catch (e) {
      toast.error('Extraction failed', { description: <ErrorList error={e} /> })
    } finally {
      setBusy(null)
    }
  }

  const runEstimate = async () => {
    const ok = await confirm({
      title: `Estimate ${missing.length} missing field${missing.length === 1 ? '' : 's'} with AI?`,
      description: (
        <>
          The AI will estimate the remaining values from what is already known. Every estimate is marked{' '}
          <span className="font-medium text-violet-700">Estimated (AI)</span> with a note explaining how it was derived, and
          flagged in the draft. Existing values are never overwritten, and the project description and claim year are never
          guessed.
        </>
      ),
      confirmLabel: 'Estimate missing',
    })
    if (!ok) return
    setBusy('estimate')
    try {
      const resp = await api.estimate(profile)
      const keys = applyFilled(resp)
      if (keys.length) toast.success(`Estimated ${keys.length} field${keys.length === 1 ? '' : 's'}`, { description: 'Review the notes under each estimated field.' })
      else toast.info('Nothing could be estimated', { description: 'There is not enough information to estimate the remaining fields.' })
    } catch (e) {
      toast.error('Estimation failed', { description: <ErrorList error={e} /> })
    } finally {
      setBusy(null)
    }
  }

  const employees = numValue(profile, 'employees')
  const headcount = numValue(profile, 'project_headcount')
  const headcountWarning =
    employees !== null && headcount !== null && headcount > employees
      ? `More people on the project (${headcount}) than employees (${employees}) — please check.`
      : null

  const yearStatus = yearCheck?.claim_year_status ?? null
  const yearTone = yearStatus ? CLAIM_YEAR_TONE[yearStatus] : null
  const year = numValue(profile, 'claim_year')
  const claimYears = calc ? Array.from({ length: calc.claim_year_max - calc.claim_year_min + 1 }, (_, i) => calc.claim_year_min + i) : []
  const yearBlocked = calc && year !== null && year < calc.claim_year_min
  const blockReason = noDescription
    ? 'Add an R&D project description first — the AI never invents one.'
    : yearError ?? (yearBlocked ? (yearCheck?.claim_year_message ?? 'Choose a year in the claim window.') : null)

  const generateButton = (
    <Tooltip content={blockReason}>
      <span className="inline-flex">
        <Button variant="primary" onClick={onGenerate} disabled={!!blockReason || !!busy} loading={generating} icon={<Wand2 className="size-4" />}>
          Generate draft
        </Button>
      </span>
    </Tooltip>
  )

  return (
    <div className="mx-auto max-w-7xl px-4 pb-16 sm:px-6">
      {/* Toolbar */}
      <div className="sticky top-14 z-20 -mx-4 mb-5 border-b border-zinc-200/70 bg-zinc-50/85 px-4 py-3 backdrop-blur sm:-mx-6 sm:px-6">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
          <div className="flex min-w-0 items-center gap-3">
            <div className="hidden w-32 sm:block">
              <div className="mb-1 flex justify-between text-[11px] text-zinc-500 tabular">
                <span>Completeness</span>
                <span>
                  {filled}/{FIELD_KEYS.length}
                </span>
              </div>
              <div className="h-1.5 overflow-hidden rounded-full bg-zinc-200">
                <div
                  className={cn('h-full rounded-full transition-all duration-500', missing.length ? 'bg-brand-500' : 'bg-emerald-500')}
                  style={{ width: `${(filled / FIELD_KEYS.length) * 100}%` }}
                />
              </div>
            </div>
            {missing.length > 0 ? (
              <Tooltip content={`Missing: ${missing.map(FIELD_LABEL).join(', ')}`}>
                <button
                  type="button"
                  onClick={() => scrollToField(missing[0])}
                  className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800 ring-1 ring-amber-200 ring-inset hover:bg-amber-100"
                >
                  <CircleDashed className="size-3.5" />
                  {missing.length} field{missing.length === 1 ? '' : 's'} missing
                </button>
              </Tooltip>
            ) : (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700 ring-1 ring-emerald-200 ring-inset">
                <CircleCheck className="size-3.5" /> All fields complete
              </span>
            )}
          </div>
          <div className="ml-auto flex flex-wrap items-center gap-2">
            {estimated.length > 0 && (
              <Tooltip content="Unconfirmed AI estimates are not counted in the tax credit.">
                <Button variant="secondary" onClick={confirmAllEstimates} disabled={!!busy || generating} icon={<CheckCheck className="size-4 text-violet-600" />}>
                  Confirm {estimated.length} estimate{estimated.length === 1 ? '' : 's'}
                </Button>
              </Tooltip>
            )}
            <Button
              variant="secondary"
              size="md"
              onClick={() => setFillOpen(true)}
              disabled={!missing.length || !!busy || generating}
              loading={busy === 'extract'}
              icon={<FileUp className="size-4" />}
            >
              <span className="hidden md:inline">Fill missing from another document</span>
              <span className="md:hidden">Fill from document</span>
            </Button>
            <Button
              variant="secondary"
              onClick={runEstimate}
              disabled={!missing.length || !!busy || generating}
              loading={busy === 'estimate'}
              icon={<Sparkles className="size-4 text-violet-600" />}
            >
              Estimate missing with AI
            </Button>
            <div className="mx-1 hidden h-6 w-px bg-zinc-200 sm:block" />
            {generateButton}
          </div>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px] xl:grid-cols-[minmax(0,1fr)_368px]">
        <div className="min-w-0 space-y-5">
          {FORM_SECTIONS.map((s, idx) => {
            const sMissing = s.fields.filter((k) => isMissing(profile[k])).length
            return (
              <Card key={s.id} className="p-5 sm:p-6">
                <div className="mb-4 flex items-start justify-between gap-4">
                  <div>
                    <h2 className="flex items-center gap-2 text-[15px] font-semibold text-zinc-900">
                      <span className="grid size-5 place-items-center rounded-md bg-zinc-100 text-[11px] font-semibold text-zinc-500">
                        {idx + 1}
                      </span>
                      {s.title}
                    </h2>
                    <p className="mt-1 text-[13px] text-zinc-500">{s.description}</p>
                  </div>
                  <span className={cn('mt-0.5 text-xs whitespace-nowrap tabular', sMissing ? 'text-amber-700' : 'text-emerald-600')}>
                    {sMissing ? `${sMissing} missing` : 'Complete'}
                  </span>
                </div>
                <div className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
                  {s.fields.map((k) => (
                    <FieldInput
                      key={k}
                      spec={FIELD_SPECS[k]}
                      field={profile[k]}
                      onChange={(v) => setField(k, v)}
                      highlight={highlight.has(k)}
                      warning={k === 'project_headcount' ? headcountWarning : null}
                      onConfirm={() => confirmEstimate(k)}
                      calcRelevant={CALC_FIELDS.includes(k)}
                      className={WIDE.includes(k) ? 'sm:col-span-2' : undefined}
                    />
                  ))}
                </div>
              </Card>
            )
          })}

          <Card className="p-5 sm:p-6">
            <h2 className="flex items-center gap-2 text-[15px] font-semibold text-zinc-900">
              <span className="grid size-5 place-items-center rounded-md bg-zinc-100 text-[11px] font-semibold text-zinc-500">4</span>
              Claim settings
            </h2>
            <p className="mt-1 text-[13px] text-zinc-500">The year the R&amp;D costs relate to, and the language of the draft.</p>
            <div className="mt-4 grid gap-x-6 gap-y-3 sm:grid-cols-2">
              <FieldInput
                spec={FIELD_SPECS.claim_year}
                field={profile.claim_year}
                onChange={(v) => setField('claim_year', v)}
                onValidationError={setYearError}
                highlight={highlight.has('claim_year')}
                status={yearTone && yearCheck?.claim_year_message ? { tone: yearTone, text: yearCheck.claim_year_message } : null}
                addon={
                  claimYears.length > 0 && (
                    <div role="group" aria-label="Claimable years" className="flex flex-wrap items-center gap-1">
                      {claimYears.map((y) => {
                        const active = profile.claim_year.value === y
                        return (
                          <button
                            key={y}
                            type="button"
                            aria-pressed={active}
                            onClick={() => setField('claim_year', y)}
                            className={cn(
                              'h-7 rounded-md px-2 text-xs font-medium tabular ring-1 ring-inset transition-colors',
                              active
                                ? 'bg-brand-600 text-white ring-brand-600'
                                : 'bg-white text-zinc-600 ring-zinc-200 hover:bg-zinc-50 hover:text-zinc-900 hover:ring-zinc-300',
                            )}
                          >
                            {y}
                          </button>
                        )
                      })}
                    </div>
                  )
                }
              />
              <div className="py-1.5">
                <div className="mb-1.5 flex items-center gap-1.5 text-[13px] font-medium text-zinc-800">
                  <Languages className="size-3.5 text-zinc-400" /> Draft language
                </div>
                <Segmented
                  ariaLabel="Draft language"
                  className="w-full"
                  value={language}
                  onChange={onLanguageChange}
                  options={[
                    { value: 'en', label: 'English' },
                    { value: 'de', label: 'Deutsch' },
                  ]}
                />
              </div>
            </div>
          </Card>

          <div className="flex flex-col items-start gap-3 rounded-xl border border-dashed border-zinc-300 p-5 sm:flex-row sm:items-center">
            <div className="min-w-0 flex-1">
              <div className="text-sm font-medium text-zinc-900">Ready to draft?</div>
              <p className="mt-0.5 text-[13px] text-zinc-500">
                {blockReason ?? (missing.length
                    ? `${missing.length} field${missing.length === 1 ? ' is' : 's are'} still missing. You can generate anyway; gaps are flagged in the draft.`
                    : 'All inputs are complete. The draft takes a few seconds to generate.')}
              </p>
            </div>
            {generateButton}
          </div>
        </div>

        <aside className="lg:sticky lg:top-[8.5rem] lg:max-h-[calc(100vh-9.5rem)] lg:self-start lg:overflow-y-auto lg:rounded-xl">
          <CalcPanel calc={calc} loading={calcLoading} error={calcError} onJumpToField={scrollToField} />
        </aside>
      </div>

      <Modal
        open={fillOpen}
        onOpenChange={(o) => busy !== 'extract' && setFillOpen(o)}
        title="Fill missing fields from another document"
        description={`Only the ${missing.length} missing field${missing.length === 1 ? '' : 's'} will be filled. Values you already have are never overwritten.`}
        className="max-w-xl"
        footer={
          <>
            <Button variant="secondary" onClick={() => setFillOpen(false)} disabled={busy === 'extract'}>
              Cancel
            </Button>
            <Button
              variant="primary"
              onClick={runFill}
              loading={busy === 'extract'}
              disabled={!fillFiles.length && !fillText.trim()}
              icon={<ArrowRight className="size-4" />}
            >
              {busy === 'extract' ? 'Extracting…' : 'Fill missing fields'}
            </Button>
          </>
        }
      >
        <UploadZone
          compact
          files={fillFiles}
          onFilesChange={setFillFiles}
          text={fillText}
          onTextChange={setFillText}
          disabled={busy === 'extract'}
        />
      </Modal>
    </div>
  )
}
