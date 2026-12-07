import { AlertTriangle, Check, FileText, Info, Quote, Sparkles, X } from 'lucide-react'
import type { ReactNode } from 'react'
import { useCallback, useEffect, useRef, useState } from 'react'
import type { FieldSpec } from '../lib/fields'
import { isMissing } from '../lib/fields'
import { formatNumber, quoteExcerpt } from '../lib/format'
import { cn } from '../lib/utils'
import type { FieldPrimitive, FieldValue } from '../types'
import { ProvenanceBadge } from './Provenance'
import { Segmented } from './ui/segmented'
import { Tooltip } from './ui/tooltip'

interface Props {
  spec: FieldSpec
  field: FieldValue
  onChange: (value: FieldPrimitive) => void
  onValidationError?: (error: string | null) => void
  highlight?: boolean
  warning?: string | null
  /** Status line from the backend (e.g. the claim-year check), shown under the field. */
  status?: { tone: 'error' | 'warning' | 'info'; text: string } | null
  /** Extra controls rendered under the input (e.g. quick-pick chips). */
  addon?: ReactNode
  className?: string
  /** Accept an AI estimate as is (source becomes "user"). Shown only for unconfirmed estimates. */
  onConfirm?: () => void
  /** The calculation uses this field, so an unconfirmed estimate is excluded from the headline figures. */
  calcRelevant?: boolean
}

const baseInput =
  'block w-full rounded-lg bg-white text-sm text-zinc-900 placeholder:text-zinc-400 shadow-xs ring-1 ring-inset transition-shadow ' +
  'focus:outline-none focus:ring-2 focus:ring-brand-500'

const ringFor = (missing: boolean, error: boolean) =>
  error ? 'ring-red-400 focus:ring-red-500' : missing ? 'ring-amber-300 bg-amber-50/30' : 'ring-zinc-200 hover:ring-zinc-300'

export function FieldInput({ spec, field, onChange, onValidationError, highlight, warning, status, addon, className, onConfirm, calcRelevant }: Props) {
  const missing = isMissing(field)
  const unconfirmed = !missing && field.source === 'estimated'
  const [error, setError] = useState<string | null>(null)
  const reportError = useCallback((message: string | null) => {
    setError(message)
    onValidationError?.(message)
  }, [onValidationError])
  const id = `field-${spec.key}`
  const helpId = `${id}-help`

  let control: React.ReactNode
  if (spec.type === 'bool') {
    const v = field.value === true ? 'yes' : field.value === false ? 'no' : 'unknown'
    control = (
      <Segmented
        ariaLabel={spec.label}
        value={v}
        invalid={missing}
        className="w-full sm:w-auto"
        options={[
          { value: 'yes', label: 'Yes' },
          { value: 'no', label: 'No' },
          { value: 'unknown', label: 'Unknown' },
        ]}
        onChange={(nv) => onChange(nv === 'yes' ? true : nv === 'no' ? false : null)}
      />
    )
  } else if (spec.type === 'text') {
    control = <TextArea id={id} spec={spec} field={field} onChange={onChange} missing={missing} describedBy={helpId} />
  } else if (spec.type === 'str') {
    control = (
      <div className="relative">
        <input
          id={id}
          type="text"
          aria-describedby={helpId}
          value={typeof field.value === 'string' ? field.value : field.value === null ? '' : String(field.value)}
          placeholder={spec.placeholder}
          onChange={(e) => onChange(e.target.value.trim() === '' ? null : e.target.value)}
          className={cn(baseInput, 'h-9 px-3', ringFor(missing, false))}
        />
      </div>
    )
  } else {
    control = (
      <NumberInput id={id} spec={spec} field={field} onChange={onChange} missing={missing} onError={reportError} describedBy={helpId} />
    )
  }

  return (
    <div
      className={cn('group/field -mx-2 rounded-lg px-2 py-1.5', highlight && 'animate-flash', className)}
      data-field={spec.key}
    >
      <div className="mb-1.5 flex items-center justify-between gap-2">
        <label htmlFor={id} className="text-[13px] font-medium text-zinc-800">
          {spec.label}
        </label>
        <div className="flex items-center gap-1.5">
          <ProvenanceBadge field={field} />
          {unconfirmed && onConfirm && (
            <Tooltip content="Accept this estimate as your value. Editing the value also confirms it.">
              <button
                type="button"
                onClick={onConfirm}
                className="inline-flex h-5 items-center gap-1 rounded-full px-2 text-[11px] font-medium text-violet-700 ring-1 ring-violet-300 ring-inset transition-colors hover:bg-violet-600 hover:text-white hover:ring-violet-600"
              >
                <Check className="size-3" /> Confirm
              </button>
            </Tooltip>
          )}
        </div>
      </div>
      {spec.type === 'year' ? (
        // Short input with the quick-pick chips beside it.
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5">
          <div className="w-24 shrink-0">{control}</div>
          {addon}
        </div>
      ) : (
        <>
          {control}
          {addon}
        </>
      )}
      <div id={helpId}>
        {error && (
          <p className="mt-1.5 flex items-center gap-1.5 text-xs text-red-600">
            <X className="size-3.5 shrink-0" /> {error}
          </p>
        )}
        {!error && warning && (
          <p className="mt-1.5 flex items-center gap-1.5 text-xs text-amber-700">
            <AlertTriangle className="size-3.5 shrink-0" /> {warning}
          </p>
        )}
        {!error && status && <StatusLine {...status} />}
        {!missing && field.source === 'extracted' && (field.source_excerpt || field.estimate_note) && <SourceNote field={field} />}
        {!missing && field.source !== 'extracted' && (field.estimate_note || unconfirmed) && (
          <EstimateNote field={field} calcRelevant={!!calcRelevant} />
        )}
        {spec.help && spec.type !== 'text' && <p className="mt-1.5 text-xs leading-relaxed text-zinc-500">{spec.help}</p>}
      </div>
    </div>
  )
}

const STATUS_STYLE = {
  error: { cls: 'text-red-600', Icon: X },
  warning: { cls: 'text-amber-700', Icon: AlertTriangle },
  info: { cls: 'text-zinc-600', Icon: Info },
} as const

function StatusLine({ tone, text }: { tone: keyof typeof STATUS_STYLE; text: string }) {
  const { cls, Icon } = STATUS_STYLE[tone]
  return (
    <p role={tone === 'error' ? 'alert' : undefined} className={cn('mt-1.5 flex gap-1.5 text-xs leading-relaxed', cls)}>
      <Icon className={cn('mt-0.5 size-3.5 shrink-0', tone === 'info' && 'text-zinc-400')} /> <span>{text}</span>
    </p>
  )
}

/** Extracted values: the verbatim source quote and, if the value was converted, the conversion note. */
function SourceNote({ field }: { field: FieldValue }) {
  return (
    <div className="mt-1.5 space-y-0.5 border-l-2 border-sky-200 pl-2 text-xs leading-relaxed">
      {field.source_excerpt && (
        <p className="flex gap-1.5 text-zinc-500" title={field.source_excerpt}>
          <Quote className="mt-0.5 size-3 shrink-0 text-sky-400" aria-label="Source quote" />
          <span className="line-clamp-2 italic">{quoteExcerpt(field.source_excerpt)}</span>
        </p>
      )}
      {field.estimate_note && (
        <p className="flex gap-1.5 text-sky-800">
          <FileText className="mt-0.5 size-3 shrink-0 text-sky-500" />
          <span>{field.estimate_note}</span>
        </p>
      )}
    </div>
  )
}

function EstimateNote({ field, calcRelevant }: { field: FieldValue; calcRelevant: boolean }) {
  const estimated = field.source === 'estimated'
  return (
    <div
      className={cn(
        'mt-1.5 flex gap-1.5 rounded-md px-2 py-1.5 text-xs leading-relaxed',
        estimated ? 'bg-violet-50 text-violet-800' : 'bg-sky-50 text-sky-800',
      )}
    >
      {estimated ? <Sparkles className="mt-0.5 size-3.5 shrink-0" /> : <FileText className="mt-0.5 size-3.5 shrink-0" />}
      <span>
        <span className="font-medium">{estimated ? 'AI estimate: ' : 'Note: '}</span>
        {field.estimate_note ?? 'Estimated from the known facts.'}
        {estimated && calcRelevant && (
          <span className="mt-0.5 block text-violet-700/80">Not counted in the tax credit until you confirm it.</span>
        )}
      </span>
    </div>
  )
}

function TextArea({
  id,
  spec,
  field,
  onChange,
  missing,
  describedBy,
}: {
  id: string
  spec: FieldSpec
  field: FieldValue
  onChange: (v: FieldPrimitive) => void
  missing: boolean
  describedBy: string
}) {
  const value = typeof field.value === 'string' ? field.value : ''
  const words = value.trim() ? value.trim().split(/\s+/).length : 0
  return (
    <div>
      {spec.help && <p className="-mt-0.5 mb-2 text-xs leading-relaxed text-zinc-500">{spec.help}</p>}
      <textarea
        id={id}
        aria-describedby={describedBy}
        value={value}
        rows={7}
        placeholder={spec.placeholder}
        onChange={(e) => onChange(e.target.value.trim() === '' ? null : e.target.value)}
        className={cn(baseInput, 'min-h-40 resize-y px-3 py-2.5 leading-relaxed', ringFor(missing, false))}
      />
      <div className="mt-1 flex justify-end text-[11px] text-zinc-400 tabular">{words} words</div>
    </div>
  )
}

function formatForDisplay(v: FieldPrimitive, type: FieldSpec['type']) {
  if (typeof v !== 'number') return ''
  if (type === 'year') return String(v)
  if (type === 'pct') return String(Math.round(v * 100) / 100)
  return formatNumber(v)
}

function NumberInput({
  id,
  spec,
  field,
  onChange,
  missing,
  onError,
  describedBy,
}: {
  id: string
  spec: FieldSpec
  field: FieldValue
  onChange: (v: FieldPrimitive) => void
  missing: boolean
  onError: (e: string | null) => void
  describedBy: string
}) {
  const isYear = spec.type === 'year'
  const isInt = spec.type === 'int' || isYear
  const [text, setText] = useState(() => formatForDisplay(field.value, spec.type))
  const [localError, setLocalError] = useState<string | null>(null)
  const [hint, setHint] = useState<string | null>(null)
  const focused = useRef(false)
  const hintTimer = useRef<number | undefined>(undefined)

  // Sync from outside (extraction, estimates, restore) when not editing.
  useEffect(() => {
    if (!focused.current) {
      setText(formatForDisplay(field.value, spec.type))
      setLocalError(null)
      onError(null)
    }
  }, [field, spec.type, onError])

  const allowed = isYear ? /^\d{0,4}$/ : isInt ? /^[\d,]*$/ : /^[\d,]*\.?\d*$/

  const flashHint = (h: string) => {
    setHint(h)
    window.clearTimeout(hintTimer.current)
    hintTimer.current = window.setTimeout(() => setHint(null), 1800)
  }

  const handle = (raw: string) => {
    const s = raw.replace(/\s/g, '')
    if (!allowed.test(s)) {
      if (s.includes('-')) flashHint('Negative values are not allowed')
      else if (isYear && /^\d{5,}$/.test(s)) flashHint('Four digits, e.g. ' + new Date().getFullYear())
      else if (isInt && /[.]/.test(s)) flashHint('Whole numbers only')
      else flashHint('Numbers only')
      return
    }
    setText(s)
    const plain = s.replace(/,/g, '')
    if (plain === '' || plain === '.') {
      setLocalError(null)
      onError(null)
      onChange(null)
      return
    }
    const n = Number(plain)
    let err: string | null = null
    if (!Number.isFinite(n)) err = 'Enter a valid number'
    else if (isYear && (plain.length < 4 || n < 1000)) err = 'Enter a four-digit year'
    else if (spec.type === 'pct' && n > 100) err = 'Must be between 0 and 100 — not saved'
    else if (n > 1e12) err = 'Value is unrealistically large — not saved'
    setLocalError(err)
    onError(err)
    if (!err) onChange(isInt ? Math.round(n) : n)
  }

  const prefix = spec.type === 'eur' ? '€' : null
  const suffix = spec.type === 'pct' ? '%' : null

  return (
    <div className="relative">
      {prefix && (
        <span className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-sm text-zinc-400">{prefix}</span>
      )}
      <input
        id={id}
        type="text"
        inputMode={isInt ? 'numeric' : 'decimal'}
        autoComplete="off"
        aria-describedby={describedBy}
        aria-invalid={!!localError}
        value={text}
        placeholder={spec.placeholder}
        onFocus={() => (focused.current = true)}
        onBlur={() => {
          focused.current = false
          if (!localError) setText(formatForDisplay(field.value, spec.type))
        }}
        onChange={(e) => handle(e.target.value)}
        className={cn(baseInput, 'h-9 tabular', prefix ? 'pl-7' : 'pl-3', suffix ? 'pr-8' : 'pr-3', ringFor(missing, !!localError))}
      />
      {suffix && (
        <span className="pointer-events-none absolute inset-y-0 right-3 flex items-center text-sm text-zinc-400">{suffix}</span>
      )}
      {hint && (
        <span className="absolute top-full right-0 z-10 mt-1 animate-fade-in rounded bg-zinc-900 px-1.5 py-0.5 text-[11px] text-white shadow">
          {hint}
        </span>
      )}
    </div>
  )
}
