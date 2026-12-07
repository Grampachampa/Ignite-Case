import { ArrowRight, CheckCheck, CircleDashed, FileUp, Sparkles, Wand2 } from 'lucide-react'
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
import { claimYearWindow, confirmFields, emptyField, estimatedFields, FIELD_LABEL, FIELD_SPECS, FORM_SECTIONS, isMissing, missingFields, numValue, userField } from '../lib/fields'
import type { ClaimYearStatus, CompanyProfile, CostCalculation, ExtractResponse, FieldKey, FieldPrimitive, Language } from '../types'
import { FIELD_KEYS } from '../types'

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

  useEffect(() => {
    const ctrl = new AbortController()
    const t = window.setTimeout(() => {
      setLoading(true)
      api
        .calculate(profile, ctrl.signal)
        .then((c) => {
          if (ctrl.signal.aborted) return
          setResult({ calc: c, year: profile.claim_year.value })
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
  }, [profile])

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
          <p>Confirm only values you have checked with the client.</p>
          <ul className="list-disc pl-5 text-zinc-700">
            {keys.map((k) => (
              <li key={k}>{FIELD_LABEL(k)}</li>
            ))}
          </ul>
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
      if (!keys.length) toast.info('No missing fields found in the source')
    } catch (e) {
      toast.error('Extraction failed', { description: <ErrorList error={e} /> })
    } finally {
      setBusy(null)
    }
  }

  const runEstimate = async () => {
    const ok = await confirm({
      title: 'Estimate missing values?',
      description: 'Estimates appear in a separate scenario until you confirm them.',
      confirmLabel: 'Estimate missing',
    })
    if (!ok) return
    setBusy('estimate')
    try {
      const resp = await api.estimate(profile)
      const keys = applyFilled(resp)
      if (!keys.length) toast.info('No estimates available')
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

  const { min, max } = claimYearWindow()
  const firstYear = calc?.claim_year_min ?? min
  const currentYear = calc?.claim_year_max ?? max
  const year = numValue(profile, 'claim_year')
  const expired = year !== null && year < firstYear
  const yearStatus = year === null ? 'missing' : expired ? 'out_of_window' : yearCheck?.claim_year_status ?? null
  const yearTone = yearStatus ? CLAIM_YEAR_TONE[yearStatus] : null
  const yearMessage = year === null
    ? `Current claim window: ${firstYear}–${currentYear}`
    : expired
      ? `${year} is outside the ${firstYear}–${currentYear} claim window.`
      : yearCheck?.claim_year_message

  const generateButton = (
    <Tooltip content={noDescription ? 'Add a project description to generate a draft.' : null}>
      <span className="inline-flex">
        <Button size="sm" variant="primary" onClick={onGenerate} disabled={noDescription || !!yearError || expired || !!busy} loading={generating} icon={<Wand2 className="size-4" />}>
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
          <div className="hidden min-w-0 items-center sm:flex">
            {missing.length > 0 && (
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
            )}
          </div>
          <div className="ml-auto flex flex-wrap items-center gap-2">
            {estimated.length > 0 && (
              <Tooltip content="Unconfirmed AI estimates are not counted in the tax credit.">
                <Button size="sm" variant="secondary" onClick={confirmAllEstimates} disabled={!!busy || generating} icon={<CheckCheck className="size-4 text-violet-600" />}>
                  Confirm {estimated.length} estimate{estimated.length === 1 ? '' : 's'}
                </Button>
              </Tooltip>
            )}
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setFillOpen(true)}
              disabled={!missing.length || !!busy || generating}
              loading={busy === 'extract'}
              icon={<FileUp className="size-4" />}
            >
              Import
            </Button>
            <Button
              size="sm"
              variant="secondary"
              onClick={runEstimate}
              disabled={!missing.length || !!busy || generating}
              loading={busy === 'estimate'}
              icon={<Sparkles className="size-4 text-violet-600" />}
            >
              Estimate
            </Button>
            <div className="mx-1 hidden h-6 w-px bg-zinc-200 sm:block" />
            {generateButton}
          </div>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px] xl:grid-cols-[minmax(0,1fr)_368px]">
        <div className="min-w-0 space-y-5">
          {FORM_SECTIONS.map((section) => (
            <Card key={section.id} className="p-5 sm:p-6">
              <h2 className="mb-4 text-[15px] font-semibold text-zinc-900">{section.title}</h2>
              <div className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
                {section.fields.map((k) => (
                  <FieldInput
                    key={k}
                    spec={FIELD_SPECS[k]}
                    field={profile[k]}
                    onChange={(v) => setField(k, v)}
                    highlight={highlight.has(k)}
                    warning={k === 'project_headcount' ? headcountWarning : null}
                    onConfirm={() => confirmEstimate(k)}
                    className={WIDE.includes(k) ? 'sm:col-span-2' : undefined}
                  />
                ))}
                </div>
              </Card>
          ))}

          <Card className="p-5 sm:p-6">
            <h2 className="text-[15px] font-semibold text-zinc-900">Claim settings</h2>
            <div className="mt-4 grid gap-x-6 gap-y-3 sm:grid-cols-2">
              <FieldInput
                spec={FIELD_SPECS.claim_year}
                field={profile.claim_year}
                onChange={(v) => setField('claim_year', v)}
                onValidationError={setYearError}
                highlight={highlight.has('claim_year')}
                status={yearTone && yearMessage
                  ? { tone: yearTone, text: yearMessage }
                  : null}
              />
              <div className="py-1.5">
                <div className="mb-1.5 flex items-center gap-1.5 text-[13px] font-medium text-zinc-800">
                  Draft language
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

        </div>

        <aside className="lg:sticky lg:top-[8.5rem] lg:max-h-[calc(100vh-9.5rem)] lg:self-start lg:overflow-y-auto lg:rounded-xl">
          <CalcPanel calc={calc} loading={calcLoading} error={calcError} onJumpToField={scrollToField} />
        </aside>
      </div>

      <Modal
        open={fillOpen}
        onOpenChange={(o) => busy !== 'extract' && setFillOpen(o)}
        title="Fill from document"
        description="Fills empty fields only."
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
