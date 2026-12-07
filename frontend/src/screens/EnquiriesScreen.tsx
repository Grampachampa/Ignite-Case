import { ArrowRight, FileClock, FileText, Trash2 } from 'lucide-react'
import { Badge } from '../components/ui/badge'
import { Button } from '../components/ui/button'
import { Card } from '../components/ui/card'
import { claimYearWindow, missingFields, numValue, sameProfile } from '../lib/fields'
import { formatDate } from '../lib/format'
import type { Enquiry } from '../lib/storage'

export function EnquiriesScreen({
  enquiries, onOpen, onDraft, onHistory, onDelete,
}: {
  enquiries: Enquiry[]
  onOpen: (enquiryId: string) => void
  onDraft: (enquiryId: string, draftId: string) => void
  onHistory: (enquiryId: string) => void
  onDelete: (enquiry: Enquiry) => void
}) {
  const ordered = [...enquiries].sort((a, b) => b.updated_at.localeCompare(a.updated_at))
  const firstYear = claimYearWindow().min
  return (
    <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6 sm:py-12">
      <h1 className="text-3xl font-semibold tracking-tight text-zinc-900">Enquiries</h1>
      {ordered.length === 0 ? (
        <Card className="mt-6 px-6 py-10 text-center">
          <p className="text-sm text-zinc-500">No saved enquiries</p>
        </Card>
      ) : (
        <Card className="mt-6 divide-y divide-zinc-100">
          {ordered.map((enquiry) => {
            const { id, profile, drafts, updated_at } = enquiry
            const latest = drafts[0]?.draft
            const current = latest && enquiry.language === latest.language && sameProfile(profile, latest.profile)
            const missing = missingFields(profile).length
            const year = numValue(profile, 'claim_year')
            const expired = year !== null && year < firstYear
            const company = String(profile.company_name.value ?? '').trim() || 'Unnamed company'
            const project = current && latest.project_title ? latest.project_title : profile.project_description.value

            return (
              <article key={id} className="grid items-start gap-3 p-4 sm:grid-cols-[minmax(0,1fr)_auto] sm:gap-x-6 sm:p-5">
                <div className="min-w-0">
                  <h2 className="text-base font-semibold wrap-break-word text-zinc-900">{company}</h2>
                  {project && <p className="mt-0.5 line-clamp-2 text-sm wrap-break-word text-zinc-600">{project}</p>}
                  <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1.5">
                    {current ? (
                      <Badge tone="green">{latest.kind === 'assessment' ? 'Assessment ready for review' : 'Draft ready for review'}</Badge>
                    ) : missing || expired ? (
                      <Badge tone="amber">{expired ? 'Check claim year' : 'Intake incomplete'}</Badge>
                    ) : <Badge tone="blue">Ready to draft</Badge>}
                    <time dateTime={updated_at} className="text-xs text-zinc-500">Updated {formatDate(updated_at, 'en', true)}</time>
                  </div>
                </div>
                <div className="flex flex-wrap gap-1.5 sm:justify-end">
                  <Button size="sm" variant={current ? 'ghost' : 'secondary'} onClick={() => onOpen(id)} icon={<ArrowRight className="size-3.5" />}>
                    {current ? 'Inputs' : 'Resume intake'}
                  </Button>
                  {latest && (
                    <Button size="sm" variant={current ? 'secondary' : 'ghost'} onClick={() => onDraft(id, latest.id)} icon={<FileText className="size-3.5" />}>
                      {current ? (latest.kind === 'assessment' ? 'Open assessment' : 'Open draft') : 'Previous draft'}
                    </Button>
                  )}
                  {drafts.length > 1 && (
                    <Button size="sm" variant="ghost" onClick={() => onHistory(id)} icon={<FileClock className="size-3.5" />}>
                      Draft history
                    </Button>
                  )}
                  <Button size="icon" variant="ghost" onClick={() => onDelete(enquiry)}
                    aria-label="Delete enquiry" title="Delete enquiry"
                    className="text-zinc-500 hover:bg-red-50 hover:text-red-700" icon={<Trash2 className="size-4" />} />
                </div>
              </article>
            )
          })}
        </Card>
      )}
    </div>
  )
}
