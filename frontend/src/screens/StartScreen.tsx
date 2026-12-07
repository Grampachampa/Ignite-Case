import { ArrowRight, FileSearch, History, PencilLine, ShieldCheck, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { UploadZone } from '../components/UploadZone'
import { Badge } from '../components/ui/badge'
import { Button } from '../components/ui/button'
import { Card } from '../components/ui/card'
import { ErrorList } from '../components/ErrorList'
import { api } from '../lib/api'
import { relativeTime } from '../lib/format'
import type { StoredDraft } from '../lib/storage'
import { cn } from '../lib/utils'
import type { ExtractResponse } from '../types'

export function StartScreen({
  onManual,
  onExtracted,
  recent,
  onOpenDraft,
  onOpenHistory,
}: {
  onManual: () => void
  onExtracted: (r: ExtractResponse) => void
  recent: StoredDraft[]
  onOpenDraft: (id: string) => void
  onOpenHistory: () => void
}) {
  const [mode, setMode] = useState<'manual' | 'upload' | null>(null)
  const [files, setFiles] = useState<File[]>([])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)

  const extract = async () => {
    setBusy(true)
    try {
      const resp = await api.extract({ files, text })
      onExtracted(resp)
    } catch (e) {
      toast.error('Extraction failed', { description: <ErrorList error={e} /> })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto max-w-4xl px-4 py-12 sm:px-6 sm:py-16">
      <div className="mx-auto max-w-2xl text-center">
        <Badge tone="brand" className="mb-4">
          Forschungszulage · BSFZ application
        </Badge>
        <h1 className="text-3xl font-semibold tracking-tight text-zinc-900 sm:text-[2.1rem]">Start a new R&D tax credit draft</h1>
        <p className="mt-3 text-[15px] leading-relaxed text-zinc-500">
          Collect the company and project facts, review every value’s source, and generate an editable BSFZ application draft
          with an indicative tax credit.
        </p>
      </div>

      <div className="mt-10 grid gap-4 sm:grid-cols-2">
        <ChoiceCard
          active={mode === 'manual'}
          icon={<PencilLine className="size-5" />}
          title="Fill in manually"
          text="Enter the company, project and cost details yourself. Best when you already have the numbers at hand."
          onClick={() => {
            setMode('manual')
            onManual()
          }}
        />
        <ChoiceCard
          active={mode === 'upload'}
          icon={<FileSearch className="size-5" />}
          title="Start from a company description"
          text="Upload PDFs or text files, or paste a description. AI extracts what it can and marks every value’s source."
          onClick={() => setMode('upload')}
          accent
        />
      </div>

      {mode === 'upload' && (
        <Card className="mt-4 animate-fade-in p-5 sm:p-6">
          <div className="mb-4 flex items-start justify-between gap-4">
            <div>
              <h2 className="text-[15px] font-semibold">Company description</h2>
              <p className="mt-1 text-[13px] text-zinc-500">
                Website text, pitch decks, project outlines, meeting notes — anything that describes the company and the R&D project.
              </p>
            </div>
          </div>
          <UploadZone files={files} onFilesChange={setFiles} text={text} onTextChange={setText} disabled={busy} />
          <div className="mt-5 flex flex-col-reverse items-stretch gap-3 sm:flex-row sm:items-center sm:justify-between">
            <p className="flex items-center gap-1.5 text-xs text-zinc-500">
              <ShieldCheck className="size-3.5 text-zinc-400" /> Values found are marked “Extracted”; nothing is invented.
            </p>
            <Button
              variant="primary"
              size="lg"
              onClick={extract}
              loading={busy}
              disabled={!files.length && !text.trim()}
              icon={busy ? undefined : <Sparkles className="size-4" />}
            >
              {busy ? 'Extracting…' : 'Extract with AI'}
            </Button>
          </div>
        </Card>
      )}

      {recent.length > 0 && (
        <div className="mt-12">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-xs font-medium tracking-wide text-zinc-500 uppercase">Recent drafts</h3>
            <button type="button" onClick={onOpenHistory} className="flex items-center gap-1 text-xs font-medium text-brand-600 hover:text-brand-700">
              <History className="size-3.5" /> View all
            </button>
          </div>
          <Card className="divide-y divide-zinc-100">
            {recent.slice(0, 3).map((s) => (
              <button
                key={s.draft.id}
                type="button"
                onClick={() => onOpenDraft(s.draft.id)}
                className="group flex w-full items-center gap-3 px-4 py-3 text-left first:rounded-t-xl last:rounded-b-xl hover:bg-zinc-50"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="truncate text-sm font-medium text-zinc-900">{s.draft.project_title || 'Untitled project'}</span>
                    {s.draft.kind === 'assessment' && <Badge tone="neutral">Assessment</Badge>}
                  </div>
                  <div className="truncate text-xs text-zinc-500">
                    {String(s.draft.profile.company_name.value ?? 'Unnamed company')} · {relativeTime(s.draft.created_at)}
                  </div>
                </div>
                <ArrowRight className="size-4 text-zinc-300 transition-transform group-hover:translate-x-0.5 group-hover:text-zinc-500" />
              </button>
            ))}
          </Card>
        </div>
      )}
    </div>
  )
}

function ChoiceCard({
  icon,
  title,
  text,
  onClick,
  active,
  accent,
}: {
  icon: React.ReactNode
  title: string
  text: string
  onClick: () => void
  active?: boolean
  accent?: boolean
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        'group relative flex flex-col items-start rounded-xl bg-white p-6 text-left shadow-xs ring-1 transition-all',
        'hover:-translate-y-0.5 hover:shadow-md focus-visible:outline-2 focus-visible:outline-brand-500',
        active ? 'ring-2 ring-brand-500' : 'ring-zinc-900/[0.07] hover:ring-zinc-300',
      )}
    >
      <div
        className={cn(
          'mb-5 grid size-10 place-items-center rounded-lg ring-1',
          accent ? 'bg-brand-50 text-brand-600 ring-brand-100' : 'bg-zinc-50 text-zinc-600 ring-zinc-200',
        )}
      >
        {icon}
      </div>
      <div className="flex w-full items-center justify-between gap-2">
        <span className="text-[15px] font-semibold text-zinc-900">{title}</span>
        <ArrowRight className="size-4 text-zinc-300 transition-transform group-hover:translate-x-0.5 group-hover:text-brand-500" />
      </div>
      <p className="mt-1.5 text-[13px] leading-relaxed text-zinc-500">{text}</p>
    </button>
  )
}
