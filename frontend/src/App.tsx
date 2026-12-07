import { FlaskConical, History, List, Loader2, LogOut, Plus } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { toast, Toaster } from 'sonner'
import { HistoryDrawer } from './components/HistoryDrawer'
import { Button } from './components/ui/button'
import { ConfirmProvider, useConfirm } from './components/ui/confirm'
import { Tooltip, TooltipProvider } from './components/ui/tooltip'
import { ErrorList } from './components/ErrorList'
import { api } from './lib/api'
import { hasAnyValue, normalizeProfile, sameProfile } from './lib/fields'
import type { Enquiry, StoredDraft, View } from './lib/storage'
import { loadWorkspace, newEnquiry, normalizeDraft, saveWorkspace } from './lib/storage'
import { DraftScreen } from './screens/DraftScreen'
import { EnquiriesScreen } from './screens/EnquiriesScreen'
import { FormScreen } from './screens/FormScreen'
import { StartScreen } from './screens/StartScreen'
import type { CompanyProfile, Draft, Health, Language } from './types'

function storageError(message: string) {
  toast.error('Not saved in browser', { id: 'storage-error', description: message })
}

type WorkspaceProps = { reviewerId?: string; onSignOut?: () => void }

function Workspace({ reviewerId, onSignOut }: WorkspaceProps) {
  const confirm = useConfirm()
  const [workspace, setWorkspace] = useState(() => loadWorkspace(reviewerId))
  const [health, setHealth] = useState<Health | null>(null)
  const [historyId, setHistoryId] = useState<string | null>(null)
  const [generating, setGenerating] = useState(false)
  const [extracting, setExtracting] = useState(false)

  useEffect(() => {
    const result = saveWorkspace(workspace, reviewerId)
    if (!result.ok) storageError(result.message)
  }, [workspace, reviewerId])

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
      if (!result.filled_fields.length) toast.info('No fields extracted')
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

  const deleteEnquiry = async ({ id, profile }: Enquiry) => {
    const company = String(profile.company_name.value ?? '').trim()
    const ok = await confirm({
      title: company ? `Delete enquiry for ${company}?` : 'Delete enquiry?',
      description: 'This permanently removes the saved inputs and all draft versions from this browser.',
      confirmLabel: 'Delete enquiry',
      danger: true,
    })
    if (!ok) return
    setWorkspace((w) => ({
      enquiries: w.enquiries.filter((entry) => entry.id !== id),
      view: 'enquiryId' in w.view && w.view.enquiryId === id ? { screen: 'queue' } : w.view,
    }))
    setHistoryId((openId) => openId === id ? null : openId)
  }

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-30 h-14 border-b border-zinc-200/80 bg-white/90 backdrop-blur">
        <div className="mx-auto flex h-full max-w-7xl items-center gap-2 px-4 sm:gap-4 sm:px-6">
          <div className="flex shrink-0 items-center gap-2.5">
            <img src="/favicon.svg" alt="" className="size-7" />
            <span className="sr-only text-[15px] font-semibold tracking-tight sm:not-sr-only">FZulG Draft Assistant</span>
          </div>

          <div className="ml-auto flex items-center gap-2">
            {health?.llm_mode === 'fake' && (
              <Tooltip content="Demo uses canned responses">
                <span className="hidden items-center gap-1.5 rounded-full bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800 ring-1 ring-amber-200 ring-inset xl:inline-flex">
                  <FlaskConical className="size-3.5" /> Demo mode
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
              <span className={onSignOut ? 'max-[375px]:sr-only' : undefined}>Enquiries</span>
            </Button>
            {enquiry && enquiry.drafts.length > 0 && (
              <Button variant="ghost" size="icon" aria-label="Draft history" title="Draft history"
                onClick={() => setHistoryId(enquiry.id)} disabled={generating} icon={<History className="size-4" />} />
            )}
            {screen !== 'start' && (
              <Button variant="secondary" className="px-2.5 sm:px-3.5"
                onClick={() => navigate({ screen: 'start' })} disabled={generating} title="New enquiry" icon={<Plus className="size-4" />}>
                <span className="max-[359px]:sr-only">New enquiry</span>
              </Button>
            )}
            {onSignOut && (
              <Button variant="ghost" size="icon" onClick={onSignOut} title="Sign out" aria-label="Sign out"
                icon={<LogOut className="size-4" />} />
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
            onDraft={openDraft} onHistory={setHistoryId} onDelete={deleteEnquiry} />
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

      {generating && <GeneratingOverlay />}
    </div>
  )
}

function GeneratingOverlay() {
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-zinc-950/25 p-4 backdrop-blur-[2px]" role="status">
      <div className="flex items-center gap-3 rounded-xl bg-white px-6 py-5 text-sm font-medium shadow-xl">
        <Loader2 className="size-5 animate-spin text-brand-600" />
        Generating draft…
      </div>
    </div>
  )
}

export default function App(props: WorkspaceProps) {
  return (
    <TooltipProvider delayDuration={250}>
      <ConfirmProvider>
        <Workspace {...props} />
        <Toaster position="bottom-right" richColors closeButton toastOptions={{ className: 'font-sans' }} />
      </ConfirmProvider>
    </TooltipProvider>
  )
}
