import { FileText, FileType2, UploadCloud, X } from 'lucide-react'
import { useRef, useState } from 'react'
import { cn } from '../lib/utils'

export const MAX_FILE_BYTES = 20 * 1024 * 1024
export const MAX_FILES = 10

const isAccepted = (f: File) => {
  const name = f.name.toLowerCase()
  return (
    f.type === 'application/pdf' || f.type === 'text/plain' || name.endsWith('.pdf') || name.endsWith('.txt')
  )
}

const fmtSize = (b: number) =>
  b < 1024 ? `${b} B` : b < 1024 * 1024 ? `${(b / 1024).toFixed(0)} KB` : `${(b / 1024 / 1024).toFixed(1)} MB`

export function UploadZone({
  files,
  onFilesChange,
  text,
  onTextChange,
  disabled,
  textPlaceholder = 'Or paste a company description, website text, or meeting notes here…',
  compact,
}: {
  files: File[]
  onFilesChange: (f: File[]) => void
  text: string
  onTextChange: (t: string) => void
  disabled?: boolean
  textPlaceholder?: string
  compact?: boolean
}) {
  const [drag, setDrag] = useState(false)
  const [errors, setErrors] = useState<string[]>([])
  const inputRef = useRef<HTMLInputElement>(null)

  const add = (list: FileList | File[]) => {
    const errs: string[] = []
    const next = [...files]
    for (const f of Array.from(list)) {
      if (!isAccepted(f)) errs.push(`“${f.name}” is not a PDF or TXT file.`)
      else if (f.size > MAX_FILE_BYTES) errs.push(`“${f.name}” is larger than 20 MB (${fmtSize(f.size)}).`)
      else if (f.size === 0) errs.push(`“${f.name}” is empty.`)
      else if (next.some((x) => x.name === f.name && x.size === f.size)) continue
      else if (next.length >= MAX_FILES) errs.push(`“${f.name}” was not added: at most ${MAX_FILES} files per upload.`)
      else next.push(f)
    }
    setErrors(errs)
    onFilesChange(next)
  }

  return (
    <div className="space-y-3">
      <div
        role="button"
        tabIndex={0}
        aria-disabled={disabled}
        onClick={() => !disabled && inputRef.current?.click()}
        onKeyDown={(e) => {
          if ((e.key === 'Enter' || e.key === ' ') && !disabled) {
            e.preventDefault()
            inputRef.current?.click()
          }
        }}
        onDragOver={(e) => {
          e.preventDefault()
          if (!disabled) setDrag(true)
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDrag(false)
          if (!disabled && e.dataTransfer.files.length) add(e.dataTransfer.files)
        }}
        className={cn(
          'flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed text-center transition-colors',
          'focus-visible:outline-2 focus-visible:outline-brand-500',
          compact ? 'px-4 py-6' : 'px-6 py-9',
          drag ? 'border-brand-500 bg-brand-50/70' : 'border-zinc-200 bg-zinc-50/60 hover:border-zinc-300 hover:bg-zinc-50',
          disabled && 'pointer-events-none opacity-60',
        )}
      >
        <div className="mb-3 grid size-10 place-items-center rounded-full bg-white shadow-xs ring-1 ring-zinc-200">
          <UploadCloud className="size-5 text-brand-600" />
        </div>
        <p className="text-sm font-medium text-zinc-800">
          Drop files here or <span className="text-brand-600">browse</span>
        </p>
        <p className="mt-1 text-xs text-zinc-500">PDF or TXT · up to 10 files · 20 MB each</p>
        <input
          ref={inputRef}
          type="file"
          multiple
          accept=".pdf,.txt,application/pdf,text/plain"
          className="hidden"
          onChange={(e) => {
            if (e.target.files) add(e.target.files)
            e.target.value = ''
          }}
        />
      </div>

      {errors.length > 0 && (
        <ul className="space-y-1 rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700 ring-1 ring-red-200 ring-inset">
          {errors.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      )}

      {files.length > 0 && (
        <ul className="divide-y divide-zinc-100 overflow-hidden rounded-lg ring-1 ring-zinc-200">
          {files.map((f, i) => (
            <li key={`${f.name}-${i}`} className="flex items-center gap-3 bg-white px-3 py-2">
              {f.name.toLowerCase().endsWith('.pdf') ? (
                <FileType2 className="size-4 shrink-0 text-red-500" />
              ) : (
                <FileText className="size-4 shrink-0 text-zinc-500" />
              )}
              <span className="min-w-0 flex-1 truncate text-sm text-zinc-800">{f.name}</span>
              <span className="text-xs text-zinc-400 tabular">{fmtSize(f.size)}</span>
              <button
                type="button"
                disabled={disabled}
                onClick={() => onFilesChange(files.filter((_, j) => j !== i))}
                className="rounded p-1 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700"
                aria-label={`Remove ${f.name}`}
              >
                <X className="size-3.5" />
              </button>
            </li>
          ))}
        </ul>
      )}

      <div>
        <div className="relative my-1 flex items-center gap-3 text-[11px] font-medium tracking-wide text-zinc-400 uppercase">
          <span className="h-px flex-1 bg-zinc-200" />
          and / or paste text
          <span className="h-px flex-1 bg-zinc-200" />
        </div>
        <textarea
          value={text}
          disabled={disabled}
          onChange={(e) => onTextChange(e.target.value)}
          rows={compact ? 4 : 6}
          placeholder={textPlaceholder}
          className="mt-2 block w-full resize-y rounded-lg bg-white px-3 py-2.5 text-sm leading-relaxed text-zinc-900 shadow-xs ring-1 ring-zinc-200 ring-inset placeholder:text-zinc-400 hover:ring-zinc-300 focus:ring-2 focus:ring-brand-500 focus:outline-none disabled:opacity-60"
        />
      </div>
    </div>
  )
}
