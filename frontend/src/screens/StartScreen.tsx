import { ArrowRight, FileSearch, PencilLine, ShieldCheck, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { UploadZone } from '../components/UploadZone'
import { Badge } from '../components/ui/badge'
import { Button } from '../components/ui/button'
import { Card } from '../components/ui/card'
import { cn } from '../lib/utils'

export function StartScreen({
  onManual,
  onExtract,
  extracting,
}: {
  onManual: () => void
  onExtract: (input: { files: File[]; text: string }) => void
  extracting: boolean
}) {
  const [uploadOpen, setUploadOpen] = useState(false)
  const [files, setFiles] = useState<File[]>([])
  const [text, setText] = useState('')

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
          icon={<PencilLine className="size-5" />}
          title="Fill in manually"
          text="Enter the company, project and cost details yourself. Best when you already have the numbers at hand."
          disabled={extracting}
          onClick={onManual}
        />
        <ChoiceCard
          active={uploadOpen}
          icon={<FileSearch className="size-5" />}
          title="Start from a company description"
          text="Upload PDFs or text files, or paste a description. AI extracts what it can and marks every value’s source."
          onClick={() => setUploadOpen(true)}
          disabled={extracting}
          accent
        />
      </div>

      {uploadOpen && (
        <Card className="mt-4 animate-fade-in p-5 sm:p-6">
          <div className="mb-4 flex items-start justify-between gap-4">
            <div>
              <h2 className="text-[15px] font-semibold">Company description</h2>
              <p className="mt-1 text-[13px] text-zinc-500">
                Website text, pitch decks, project outlines, meeting notes — anything that describes the company and the R&D project.
              </p>
            </div>
          </div>
          <UploadZone files={files} onFilesChange={setFiles} text={text} onTextChange={setText} disabled={extracting} />
          <div className="mt-5 flex flex-col-reverse items-stretch gap-3 sm:flex-row sm:items-center sm:justify-between">
            <p className="flex items-center gap-1.5 text-xs text-zinc-500">
              <ShieldCheck className="size-3.5 text-zinc-400" /> Values found are marked “Extracted”; nothing is invented.
            </p>
            <Button
              variant="primary"
              size="lg"
              onClick={() => onExtract({ files, text })}
              loading={extracting}
              disabled={!files.length && !text.trim()}
              icon={<Sparkles className="size-4" />}
            >
              {extracting ? 'Extracting…' : 'Extract with AI'}
            </Button>
          </div>
        </Card>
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
  disabled,
}: {
  icon: React.ReactNode
  title: string
  text: string
  onClick: () => void
  active?: boolean
  accent?: boolean
  disabled?: boolean
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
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
