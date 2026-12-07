import { ArrowRight, FileSearch, PencilLine, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { UploadZone } from '../components/UploadZone'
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
      <h1 className="text-3xl font-semibold tracking-tight text-zinc-900">New enquiry</h1>

      <div className="mt-6 grid gap-4 sm:grid-cols-2">
        <ChoiceCard
          icon={<PencilLine className="size-5" />}
          title="Fill in manually"
          disabled={extracting}
          onClick={onManual}
        />
        <ChoiceCard
          active={uploadOpen}
          icon={<FileSearch className="size-5" />}
          title="Import from document"
          onClick={() => setUploadOpen(true)}
          disabled={extracting}
          accent
        />
      </div>

      {uploadOpen && (
        <Card className="mt-4 animate-fade-in p-5 sm:p-6">
          <UploadZone files={files} onFilesChange={setFiles} text={text} onTextChange={setText} disabled={extracting} />
          <div className="mt-4 flex justify-end">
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
  onClick,
  active,
  accent,
  disabled,
}: {
  icon: React.ReactNode
  title: string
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
        'group relative flex flex-col items-start rounded-xl bg-white p-5 text-left shadow-xs ring-1 transition-all',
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
    </button>
  )
}
