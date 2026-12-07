import { CheckCircle2, CircleHelp, Eye, FileClock, FileSearch, Pencil, RotateCcw, Trash2, XCircle } from 'lucide-react'
import { formatDate } from '../lib/format'
import type { StoredDraft } from '../lib/storage'
import { cn } from '../lib/utils'
import type { EligibilityVerdict } from '../types'
import { Badge } from './ui/badge'
import { Button } from './ui/button'
import { Sheet } from './ui/dialog'

const VERDICT: Record<EligibilityVerdict, { label: string; tone: 'green' | 'red' | 'amber'; icon: React.ReactNode }> = {
  eligible: { label: 'Eligible', tone: 'green', icon: <CheckCircle2 className="size-3" /> },
  not_eligible: { label: 'Not eligible', tone: 'red', icon: <XCircle className="size-3" /> },
  unsure: { label: 'Unsure', tone: 'amber', icon: <CircleHelp className="size-3" /> },
}

export function HistoryDrawer({
  open,
  onOpenChange,
  drafts,
  currentId,
  onOpen,
  onRestore,
  onDelete,
}: {
  open: boolean
  onOpenChange: (o: boolean) => void
  drafts: StoredDraft[]
  currentId: string | null
  onOpen: (id: string) => void
  onRestore: (id: string) => void
  onDelete: (id: string) => void
}) {
  return (
    <Sheet
      open={open}
      onOpenChange={onOpenChange}
      title="Draft history"
      description={`${drafts.length} draft${drafts.length === 1 ? '' : 's'} saved in this browser`}
    >
      {drafts.length === 0 ? (
        <div className="flex flex-col items-center px-8 py-20 text-center">
          <div className="grid size-12 place-items-center rounded-full bg-zinc-100">
            <FileClock className="size-5 text-zinc-400" />
          </div>
          <p className="mt-4 text-sm font-medium text-zinc-800">No drafts yet</p>
          <p className="mt-1 text-[13px] text-zinc-500">Generated drafts, including your edits, will appear here.</p>
        </div>
      ) : (
        <ul className="space-y-2 p-3">
          {drafts.map((s) => {
            const d = s.draft
            const v = VERDICT[d.eligibility?.verdict] ?? VERDICT.unsure
            const current = d.id === currentId
            return (
              <li
                key={d.id}
                className={cn(
                  'group rounded-lg p-3 ring-1 transition-colors',
                  current ? 'bg-brand-50/50 ring-brand-200' : 'ring-zinc-200 hover:bg-zinc-50',
                )}
              >
                <button type="button" className="block w-full text-left" onClick={() => onOpen(d.id)}>
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="truncate text-[13px] font-medium text-zinc-500">
                        {String(d.profile.company_name.value ?? 'Unnamed company')}
                      </div>
                      <div className="mt-0.5 line-clamp-2 text-sm font-medium text-zinc-900">{d.project_title || 'Untitled project'}</div>
                    </div>
                    {current && <Badge tone="brand">Current</Badge>}
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-1.5 text-xs text-zinc-500">
                    <span>{formatDate(d.created_at, 'en', true)}</span>
                    <Badge tone="neutral" className="uppercase">
                      {d.language}
                    </Badge>
                    {d.kind === 'assessment' && (
                      <Badge tone="neutral">
                        <FileSearch className="size-3" /> Assessment
                      </Badge>
                    )}
                    <Badge tone={v.tone}>
                      {v.icon} {v.label}
                    </Badge>
                    {s.edited && (
                      <Badge tone="neutral">
                        <Pencil className="size-3" /> Edited
                      </Badge>
                    )}
                  </div>
                </button>
                <div className="mt-2.5 flex items-center gap-1 border-t border-zinc-100 pt-2">
                  <Button size="sm" variant="ghost" onClick={() => onOpen(d.id)} icon={<Eye className="size-3.5" />}>
                    Open
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => onRestore(d.id)} icon={<RotateCcw className="size-3.5" />}>
                    Restore inputs
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    className="ml-auto text-zinc-400 hover:bg-red-50 hover:text-red-600"
                    onClick={() => onDelete(d.id)}
                    aria-label="Delete draft"
                    icon={<Trash2 className="size-3.5" />}
                  />
                </div>
              </li>
            )
          })}
        </ul>
      )}
    </Sheet>
  )
}
