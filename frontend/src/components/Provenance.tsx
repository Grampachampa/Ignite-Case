import { CircleDashed, FileText, Sparkles } from 'lucide-react'
import { isMissing } from '../lib/fields'
import type { FieldValue } from '../types'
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
        <Badge tone="violet">
          <Sparkles className="size-3" /> AI estimate
        </Badge>
      )
    default:
      return null
  }
}
