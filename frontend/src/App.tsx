import { Check, FlaskConical, History, List, Loader2, Plus } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { toast, Toaster } from 'sonner'
import { HistoryDrawer } from './components/HistoryDrawer'
import { Button } from './components/ui/button'
import { ConfirmProvider, useConfirm } from './components/ui/confirm'
import { Tooltip, TooltipProvider } from './components/ui/tooltip'
import { ErrorList } from './components/ErrorList'
import { api, MOCK_MODE } from './lib/api'
import { hasAnyValue, normalizeProfile, sameProfile } from './lib/fields'
import type { Enquiry, StoredDraft, View } from './lib/storage'
import { loadWorkspace, newEnquiry, normalizeDraft, saveWorkspace } from './lib/storage'
import { cn } from './lib/utils'
import { DraftScreen } from './screens/DraftScreen'
import { EnquiriesScreen } from './screens/EnquiriesScreen'
import { FormScreen } from './screens/FormScreen'
import { StartScreen } from './screens/StartScreen'
import type { CompanyProfile, Draft, Health, Language } from './types'

function storageError(message: string) {
  toast.error('Not saved in browser', { id: 'storage-error', description: message })
}

function Workspace() {
  const confirm = useConfirm()
  const [workspace, setWorkspace] = useState(loadWorkspace)
  const [health, setHealth] = useState<Health | null>(null)
  const [historyId, setHistoryId] = useState<string | null>(null)
  const [generating, setGenerating] = useState(false)
  const [extracting, setExtracting] = useState(false)

  useEffect(() => {
    const result = saveWorkspace(workspace)
    if (!result.ok) storageError(result.message)
  }, [workspace])

  useEffect(() => {
    api.health().then(setHealth).catch(() => setHealth({ status: 'unreachable', llm_mode: 'unknown' }))
  }, [])

  const { view, enquiries } = workspace
  const screen = view.screen
  const enquiryId = 'enquiryId' in view ? view.enquiryId : null
  const enquiry = enquiries.find((e) => e.id === enquiryId)
  const current = view.screen === 'draft'
    ? enquiry?.drafts.find((s) => s.draft.id === view.draftId)
    : enquiry?.drafts[0]
  const history = enquiries.find((e) => e.id === historyId)

  const navigate = (next: View) => {
    setWorkspace((w) => ({ ...w, view: next }))
    window.scrollTo({ top: 0 })
  }

  const editEnquiry = useCallback((id: string, update: (e: Enquiry) => Enquiry, nextView?: View) => {
    const updated_at = new Date().toISOString()
    setWorkspace((w) => ({
      enquiries: w.enquiries.map((e) => e.id === id ? { ...update(e), updated_at } : e),
      view: nextView ?? w.view,
    }))
  }, [])

  const setProfile = useCallback((update: (p: CompanyProfile) => CompanyProfile) => {
    if (enquiryId) editEnquiry(enquiryId, (e) => ({ ...e, profile: update(e.profile) }))
  }, [editEnquiry, enquiryId])

  const startIntake = (profile?: CompanyProfile) => {
    const entry = newEnquiry(profile)
    setWorkspace((w) => ({
      enquiries: [...w.enquiries, entry],
      view: { screen: 'form', enquiryId: entry.id },
    }))
    window.scrollTo({ top: 0 })
  }

  const extract = async (input: { files: File[]; text: string }) => {
    setExtracting(true)
    try {
      const result = await api.extract(input)
      startIntake(normalizeProfile(result.profile))
      toast.success(`Extracted ${result.filled_fields.length} field${result.filled_fields.length === 1 ? '' : 's'}`, {
        description: 'Review the sources and fill in any gaps.',
      })
    } catch (e) {
      toast.error('Extraction failed', { description: <ErrorList error={e} /> })
    } finally {
      setExtracting(false)
    }
  }

  const generate = async (id: string, profile: CompanyProfile, language: Language, previous?: StoredDraft) => {
    if (previous?.edited) {
      const ok = await confirm({
        title: 'Generate a new draft?',
        description: 'Your edits to the previous version will remain in this enquiry’s draft history.',
        confirmLabel: 'Generate new draft',
      })
      if (!ok) return
    }
    setGenerating(true)
    try {
      const draft = normalizeDraft(await api.draft(profile, language))
      const entry: StoredDraft = { draft, edited: false, updated_at: new Date().toISOString() }
      editEnquiry(id, (e) => ({ ...e, drafts: [entry, ...e.drafts.filter((s) => s.draft.id !== draft.id)] }),
        { screen: 'draft', enquiryId: id, draftId: draft.id })
      window.scrollTo({ top: 0 })
      if (draft.kind === 'assessment') {
        toast.info('Preliminary assessment generated', {
          description: 'Review the memo for the reasons and what could change the assessment.',
        })
      } else toast.success('Draft generated', { description: 'Review the sections flagged in the margin, then export.' })
    } catch (e) {
      toast.error('Draft generation failed', { description: <ErrorList error={e} /> })
    } finally {
      setGenerating(false)
    }
  }

  const updateDraft = useCallback((draft: Draft) => {
    if (!enquiryId) return
    const updated_at = new Date().toISOString()
    editEnquiry(enquiryId, (e) => ({
      ...e,
      drafts: e.drafts.map((s) => s.draft.id === draft.id ? { draft, edited: true, updated_at } : s),
    }))
  }, [editEnquiry, enquiryId])

  const openDraft = (id: string, draftId: string) => {
    setHistoryId(null)
    navigate({ screen: 'draft', enquiryId: id, draftId })
  }

  const restoreInputs = async (id: string, draftId: string) => {
    const entry = enquiries.find((e) => e.id === id)
    const draft = entry?.drafts.find((s) => s.draft.id === draftId)?.draft
    if (!entry || !draft) return
    if (hasAnyValue(entry.profile) && (entry.language !== draft.language || !sameProfile(entry.profile, draft.profile))) {
      const ok = await confirm({
        title: 'Restore this version’s inputs?',
        description: 'This will replace the saved inputs for this enquiry with the inputs used for this draft.',
        confirmLabel: 'Restore inputs',
      })
      if (!ok) return
    }
    editEnquiry(id, (e) => ({ ...e, profile: normalizeProfile(draft.profile), language: draft.language }),
      { screen: 'form', enquiryId: id })
    setHistoryId(null)
    window.scrollTo({ top: 0 })
    toast.success('Inputs restored')
  }

  const deleteDraft = async (id: string, draftId: string) => {
    const ok = await confirm({
      title: 'Delete this draft?',
      description: 'The draft and your edits to it will be removed from this browser. The enquiry will stay saved.',
      confirmLabel: 'Delete',
      danger: true,
    })
    if (!ok) return
    const nextView = view.screen === 'draft' && view.enquiryId === id && view.draftId === draftId
      ? { screen: 'form' as const, enquiryId: id }
      : undefined
    editEnquiry(id, (e) => ({ ...e, drafts: e.drafts.filter((s) => s.draft.id !== draftId) }), nextView)
  }

  const stepIndex = screen === 'draft' ? 1 : 0
  const steps = [
    { id: 'form', label: 'Inputs', enabled: true },
    { id: 'draft', label: current?.draft.kind === 'assessment' ? 'Assessment' : 'Draft', enabled: !!current },
  ] as const


  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-30 h-14 border-b border-zinc-200/80 bg-white/90 backdrop-blur">
        <div className="mx-auto flex h-full max-w-7xl items-center gap-2 px-4 sm:gap-4 sm:px-6">
          <div className="flex shrink-0 items-center gap-2.5">
            <img src="/favicon.svg" alt="" className="size-7" />
            <span className="sr-only text-[15px] font-semibold tracking-tight sm:not-sr-only">FZulG Draft Assistant</span>
          </div>

          {enquiry && <nav className="hidden items-center gap-1 lg:flex" aria-label="Progress">
            {steps.map((s, i) => (
              <div key={s.id} className="flex items-center gap-1">
                {i > 0 && <span className="mx-1 h-px w-5 bg-zinc-200" />}
                <button
                  type="button"
                  disabled={!s.enabled || generating}
                  onClick={() => {
                    if (s.id === screen) return
                    if (s.id === 'form') navigate({ screen: 'form', enquiryId: enquiry.id })
                    else if (current) openDraft(enquiry.id, current.draft.id)
                  }}
                  aria-current={s.id === screen ? 'step' : undefined}
                  className={cn(
                    'flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[13px] font-medium transition-colors',
                    s.id === screen ? 'bg-zinc-900 text-white' : s.enabled ? 'text-zinc-600 hover:bg-zinc-100' : 'text-zinc-300',
                  )}
                >
                  <span
                    className={cn(
                      'grid size-4 place-items-center rounded-full text-[10px]',
                      s.id === screen ? 'bg-white/20' : i < stepIndex ? 'bg-emerald-100 text-emerald-700' : 'bg-zinc-100',
                    )}
                  >
                    {i < stepIndex ? <Check className="size-2.5" /> : i + 1}
                  </span>
                  {s.label}
                </button>
              </div>
            ))}
          </nav>}

          <div className="ml-auto flex items-center gap-2">
            {(health?.llm_mode === 'fake' || MOCK_MODE) && (
              <Tooltip content={MOCK_MODE ? 'Using the in-browser mock backend (?mock=1).' : 'The backend uses a fake LLM with canned responses.'}>
                <span className="hidden items-center gap-1.5 rounded-full bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800 ring-1 ring-amber-200 ring-inset xl:inline-flex">
                  <FlaskConical className="size-3.5" /> Demo mode (fake LLM)
                </span>
              </Tooltip>
            )}
            {health?.status === 'unreachable' && (
              <Tooltip content="Start the backend: uv run uvicorn fzulg.api:app --port 8000">
                <span className="hidden items-center gap-1.5 rounded-full bg-red-50 px-2.5 py-1 text-xs font-medium text-red-700 ring-1 ring-red-200 ring-inset lg:inline-flex">
                  <span className="size-1.5 rounded-full bg-red-500" /> Backend offline
                </span>
              </Tooltip>
            )}
            <Button variant={screen === 'queue' ? 'secondary' : 'ghost'} aria-current={screen === 'queue' ? 'page' : undefined}
              onClick={() => navigate({ screen: 'queue' })} disabled={generating || extracting} icon={<List className="size-4" />}>
              Enquiries
            </Button>
            {enquiry && enquiry.drafts.length > 0 && (
              <Button variant="ghost" size="icon" aria-label="Draft history" title="Draft history"
                onClick={() => setHistoryId(enquiry.id)} disabled={generating} icon={<History className="size-4" />} />
            )}
            {screen !== 'start' && (
              <Button variant="secondary" onClick={() => navigate({ screen: 'start' })} disabled={generating} icon={<Plus className="size-4" />}>
                New case
              </Button>
            )}
          </div>
        </div>
      </header>

      <main>
        {screen === 'start' && (
          <StartScreen onManual={() => startIntake()} onExtract={extract} extracting={extracting} />
        )}
        {screen === 'queue' && (
          <EnquiriesScreen enquiries={enquiries} onOpen={(id) => navigate({ screen: 'form', enquiryId: id })}
            onDraft={openDraft} onHistory={setHistoryId} />
        )}
        {screen === 'form' && enquiry && (
          <FormScreen
            key={enquiry.id}
            profile={enquiry.profile}
            onProfileChange={setProfile}
            language={enquiry.language}
            onLanguageChange={(language) => editEnquiry(enquiry.id, (e) => ({ ...e, language }))}
            generating={generating}
            onGenerate={() => generate(enquiry.id, enquiry.profile, enquiry.language, current)}
          />
        )}
        {screen === 'draft' && enquiry && current && (
          <DraftScreen
            key={current.draft.id}
            stored={current}
            onChange={updateDraft}
            onBack={() => navigate({ screen: 'form', enquiryId: enquiry.id })}
            regenerating={generating}
            onRegenerate={() => generate(enquiry.id, current.draft.profile, current.draft.language, current)}
          />
        )}
      </main>

      <HistoryDrawer
        open={!!history}
        onOpenChange={(open) => { if (!open) setHistoryId(null) }}
        drafts={history?.drafts ?? []}
        currentId={view.screen === 'draft' ? view.draftId : null}
        onOpen={(id) => history && openDraft(history.id, id)}
        onRestore={(id) => history && restoreInputs(history.id, id)}
        onDelete={(id) => history && deleteDraft(history.id, id)}
      />

      {generating && enquiry && <GeneratingOverlay language={enquiry.language} />}
    </div>
  )
}

function GeneratingOverlay({ language }: { language: Language }) {
  const steps = ['Assessing the R&D character', 'Framing the project', 'Stating the technical uncertainty', 'Listing qualifying R&D activities']
  const [i, setI] = useState(0)
  useEffect(() => {
    const t = window.setInterval(() => setI((x) => Math.min(x + 1, steps.length - 1)), 1800)
    return () => window.clearInterval(t)
  }, [steps.length])
  return (
    <div className="fixed inset-0 z-50 grid animate-fade-in place-items-center bg-zinc-950/25 p-4 backdrop-blur-[2px]" role="status" aria-live="polite">
      <div className="w-full max-w-sm rounded-xl bg-white p-6 shadow-2xl ring-1 ring-zinc-900/5">
        <div className="flex items-center gap-3">
          <div className="grid size-10 place-items-center rounded-full bg-brand-50">
            <Loader2 className="size-5 animate-spin text-brand-600" />
          </div>
          <div>
            <div className="text-[15px] font-semibold">Writing your draft…</div>
            <div className="text-xs text-zinc-500">In {language === 'de' ? 'German' : 'English'} · usually takes a few seconds</div>
          </div>
        </div>
        <ul className="mt-5 space-y-2">
          {steps.map((s, j) => (
            <li key={s} className={cn('flex items-center gap-2 text-[13px] transition-colors', j < i ? 'text-zinc-500' : j === i ? 'text-zinc-900' : 'text-zinc-300')}>
              {j < i ? (
                <Check className="size-3.5 text-emerald-600" />
              ) : j === i ? (
                <Loader2 className="size-3.5 animate-spin text-brand-600" />
              ) : (
                <span className="size-3.5 rounded-full border border-zinc-200" />
              )}
              {s}
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}

export default function App() {
  return (
    <TooltipProvider delayDuration={250}>
      <ConfirmProvider>
        <Workspace />
        <Toaster position="bottom-right" richColors closeButton toastOptions={{ className: 'font-sans' }} />
      </ConfirmProvider>
    </TooltipProvider>
  )
}
