import { AlertTriangle, ArrowLeft, Download, FileText, Pencil, RefreshCw } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { DraftDocument } from '../components/DraftDocument'
import { CONF_DOT, missingCostInputs, reviewItems } from '../lib/draft'
import { Badge } from '../components/ui/badge'
import { Button } from '../components/ui/button'
import { useConfirm } from '../components/ui/confirm'
import { Segmented } from '../components/ui/segmented'
import { Tooltip } from '../components/ui/tooltip'
import { api, errorMessage, saveBlob } from '../lib/api'
import { FIELD_LABEL, shortLabel } from '../lib/fields'
import type { StoredDraft } from '../lib/storage'
import { loadDocMode, saveDocMode } from '../lib/storage'
import { cn } from '../lib/utils'
import type { Confidence, Draft, ExportFormat, ExportMode } from '../types'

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
  const confirm = useConfirm()
  const [mode, setModeState] = useState<ExportMode>(loadDocMode)
  const [exporting, setExporting] = useState<null | ExportFormat>(null)

  const setMode = (m: ExportMode) => {
    setModeState(m)
    saveDocMode(m)
  }

  const calc = draft.calculation
  const estimated = calc?.estimated_inputs ?? []
  const missingCost = missingCostInputs(calc)

  const doExport = async (format: ExportFormat) => {
    if (mode === 'clean' && (estimated.length || missingCost.length)) {
      const ok = await confirm({
        title: 'Export a clean copy with open cost issues?',
        description: (
          <div className="space-y-2">
            <p>The clean copy omits the review notes below.</p>
            <ul className="list-disc space-y-1 pl-5">
              {estimated.length > 0 && (
                <li>
                  {estimated.length} unconfirmed AI estimate{estimated.length === 1 ? ' is' : 's are'} excluded from the tax credit:{' '}
                  {estimated.map((k) => shortLabel(FIELD_LABEL(k))).join(', ')}.
                </li>
              )}
              {missingCost.length > 0 && <li>Missing cost inputs are counted as 0: {missingCost.map((k) => shortLabel(FIELD_LABEL(k))).join(', ')}.</li>}
            </ul>
            <p>Confirm the estimates or fill the gaps in the inputs and regenerate for a complete figure.</p>
          </div>
        ),
        confirmLabel: 'Export anyway',
      })
      if (!ok) return
    }
    setExporting(format)
    try {
      const { blob, filename } = await api.exportDraft(draft, format, mode)
      saveBlob(blob, filename)
      toast.success(`Downloaded ${filename}`)
    } catch (e) {
      toast.error(`${format === 'pdf' ? 'PDF' : 'Word'} export failed`, { description: errorMessage(e) })
    } finally {
      setExporting(null)
    }
  }

  return (
    <div className="pb-24">
      {/* Action bar */}
      <div className="sticky top-14 z-20 border-b border-zinc-200/70 bg-zinc-50/85 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-3 gap-y-2 px-4 py-3 sm:px-6">
          <Button variant="ghost" onClick={onBack} icon={<ArrowLeft className="size-4" />} className="-ml-2">
            Back to inputs
          </Button>
          {stored.edited && <Badge tone="neutral"><Pencil className="size-3" /> Edited</Badge>}
          {mode === 'review' && <ReviewSummary draft={draft} />}

          <div className="ml-auto flex flex-wrap items-center gap-2">
            <Tooltip
              content={
                mode === 'review'
                  ? 'Review copy: with margin notes, eligibility, consultant notes and input data.'
                  : 'Clean copy: application content only, confirmed figures only.'
              }
            >
              <span className="inline-flex">
                <Segmented
                  ariaLabel="Document version"
                  value={mode}
                  onChange={setMode}
                  options={[
                    { value: 'review', label: 'Review' },
                    { value: 'clean', label: 'Clean' },
                  ]}
                />
              </span>
            </Tooltip>
            <span className="mx-0.5 hidden h-6 w-px bg-zinc-200 sm:block" />
            <Button variant="ghost" onClick={onRegenerate} loading={regenerating} icon={<RefreshCw className="size-4" />}>
              Regenerate
            </Button>
            <Button
              variant="secondary"
              onClick={() => doExport('docx')}
              loading={exporting === 'docx'}
              disabled={!!exporting}
              icon={<FileText className="size-4 text-sky-600" />}
            >
              Word
            </Button>
            <Button variant="primary" onClick={() => doExport('pdf')} loading={exporting === 'pdf'} disabled={!!exporting} icon={<Download className="size-4" />}>
              PDF
            </Button>
          </div>
        </div>
      </div>

      <div className="px-4 pt-8 sm:px-6">
        <DraftDocument draft={draft} mode={mode} onChange={onChange} />
      </div>
    </div>
  )
}

const LEVEL_TEXT: Record<Exclude<Confidence, 'strong'>, (n: number) => string> = {
  weak: (n) => `${n} weak`,
  needs_review: (n) => `${n} to review`,
}

function ReviewSummary({ draft }: { draft: Draft }) {
  const items = reviewItems(draft)
  const warnings = draft.notes.filter((n) => n.severity === 'warning').length
  const jump = (id: string) => document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  const levels = (['weak', 'needs_review'] as const)
    .map((level) => ({ level, list: items.filter((i) => i.confidence === level) }))
    .filter((x) => x.list.length)

  if (!levels.length && !warnings) return null

  const chip = 'inline-flex items-center gap-1.5 rounded-full px-2 py-1 text-xs font-medium text-zinc-600 transition-colors hover:bg-white hover:text-zinc-900 hover:shadow-xs hover:ring-1 hover:ring-zinc-200'
  return (
    <div className="flex items-center gap-0.5">
      <span className="mr-1 hidden h-4 w-px bg-zinc-200 lg:block" />
      {levels.map(({ level, list }) => (
        <Tooltip key={level} content={list.map((i) => i.title).join(' · ')}>
          <button type="button" className={chip} onClick={() => jump(list[0].id)}>
            <span className={cn('size-1.5 rounded-full', CONF_DOT[level])} />
            {LEVEL_TEXT[level](list.length)}
          </button>
        </Tooltip>
      ))}
      {warnings > 0 && (
        <Tooltip content="Warnings in the consultant notes">
          <button type="button" className={chip} onClick={() => jump('sec-notes')}>
            <AlertTriangle className="size-3.5 text-amber-600" />
            {warnings} warning{warnings === 1 ? '' : 's'}
          </button>
        </Tooltip>
      )}
    </div>
  )
}
