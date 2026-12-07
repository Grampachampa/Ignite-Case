import { CircleDashed, FileText, Sparkles, UserRound } from 'lucide-react'
import { isMissing } from '../lib/fields'
import type { Confidence, FieldValue } from '../types'
import { Badge } from './ui/badge'
import { Tooltip } from './ui/tooltip'

export function ProvenanceBadge({ field }: { field: FieldValue }) {
  if (isMissing(field))
    return (
      <Badge tone="amber">
        <CircleDashed className="size-3" /> Missing
      </Badge>
    )
  switch (field.source) {
    case 'extracted':
      return (
        <Tooltip content="Taken from an uploaded document or pasted text">
          <Badge tone="blue">
            <FileText className="size-3" /> Extracted
          </Badge>
        </Tooltip>
      )
    case 'estimated':
      return (
        <Tooltip content={field.estimate_note ?? 'Estimated by AI from the known facts'}>
          <Badge tone="violet">
            <Sparkles className="size-3" /> Estimated (AI)
          </Badge>
        </Tooltip>
      )
    default:
      return (
        <Badge tone="neutral">
          <UserRound className="size-3" /> User
        </Badge>
      )
  }
}

const CONF: Record<Confidence, { tone: 'green' | 'amber' | 'red'; label: string; dot: string }> = {
  strong: { tone: 'green', label: 'Strong', dot: 'bg-emerald-500' },
  needs_review: { tone: 'amber', label: 'Needs review', dot: 'bg-amber-500' },
  weak: { tone: 'red', label: 'Weak', dot: 'bg-red-500' },
}

export function ConfidenceBadge({ confidence, label }: { confidence: Confidence; label?: string }) {
  const c = CONF[confidence] ?? CONF.needs_review
  return (
    <Badge tone={c.tone}>
      <span className={`size-1.5 rounded-full ${c.dot}`} />
      {label ?? c.label}
    </Badge>
  )
}
