import { Check, FlaskConical, History, Loader2, Plus } from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { toast, Toaster } from 'sonner'
import { HistoryDrawer } from './components/HistoryDrawer'
import { Button } from './components/ui/button'
import { ConfirmProvider, useConfirm } from './components/ui/confirm'
import { Tooltip, TooltipProvider } from './components/ui/tooltip'
import { ErrorList } from './components/ErrorList'
import { api, MOCK_MODE } from './lib/api'
import { emptyProfile, hasAnyValue, normalizeProfile, sameProfile } from './lib/fields'
import type { Screen, StoredDraft, WorkingState } from './lib/storage'
import { clearWorking, loadDrafts, loadWorking, normalizeDraft, saveDrafts, saveWorking } from './lib/storage'
import { cn } from './lib/utils'
import { DraftScreen } from './screens/DraftScreen'
import { FormScreen } from './screens/FormScreen'
import { StartScreen } from './screens/StartScreen'
import type { CompanyProfile, Draft, ExtractResponse, Health, Language } from './types'

const initialWorking = (): WorkingState => ({ screen: 'start', profile: emptyProfile(), language: 'en', currentDraftId: null })

function storageError(message: string) {
  toast.error('Not saved in browser', { id: 'storage-error', description: message })
}

function Workspace() {
  const confirm = useConfirm()
  const [working, setWorking] = useState<WorkingState>(() => loadWorking() ?? initialWorking())
  const [drafts, setDrafts] = useState<StoredDraft[]>(loadDrafts)
  const [health, setHealth] = useState<Health | null>(null)
  const [historyOpen, setHistoryOpen] = useState(false)
  const [generating, setGenerating] = useState(false)

  // Persist working state & history.
  useEffect(() => {
    const r = saveWorking(working)
    if (!r.ok) storageError(r.message)
  }, [working])
  useEffect(() => {
    const r = saveDrafts(drafts)
    if (!r.ok) storageError(r.message)
  }, [drafts])

  useEffect(() => {
    api
      .health()
      .then(setHealth)
      .catch(() => setHealth({ status: 'unreachable', llm_mode: 'unknown' }))
  }, [])

  const current = useMemo(() => drafts.find((d) => d.draft.id === working.currentDraftId) ?? null, [drafts, working.currentDraftId])

  // A draft screen without a draft (e.g. deleted) falls back to the form.
  const screen: Screen = working.screen === 'draft' && !current ? 'form' : working.screen

  const go = (s: Screen) => {
    setWorking((w) => ({ ...w, screen: s }))
    window.scrollTo({ top: 0 })
  }
  const setProfile = useCallback((updater: (p: CompanyProfile) => CompanyProfile) => {
    setWorking((w) => ({ ...w, profile: updater(w.profile) }))
  }, [])
  const setLanguage = (language: Language) => setWorking((w) => ({ ...w, language }))

  const generate = async (profile: CompanyProfile, language: Language, editedDraft: StoredDraft | null) => {
    if (editedDraft?.edited) {
      const ok = await confirm({
        title: 'Generate a new draft?',
        description: 'This will create a new draft; your edits to the previous draft remain in history.',
        confirmLabel: 'Generate new draft',
      })
      if (!ok) return
    }
    setGenerating(true)
    try {
      const draft = normalizeDraft(await api.draft(profile, language))
      const entry: StoredDraft = { draft, edited: false, updated_at: new Date().toISOString() }
      setDrafts((list) => [entry, ...list.filter((d) => d.draft.id !== draft.id)])
      setWorking((w) => ({ ...w, currentDraftId: draft.id, screen: 'draft' }))
      window.scrollTo({ top: 0 })
      if (draft.kind === 'assessment')
        toast.info('Preliminary assessment generated', {
          description: 'The facts do not support an R&D claim as they stand. The memo explains why and what could change that.',
        })
      else toast.success('Draft generated', { description: 'Review the sections flagged in the margin, then export.' })
    } catch (e) {
      toast.error('Draft generation failed', { description: <ErrorList error={e} /> })
    } finally {
      setGenerating(false)
    }
  }

  const updateDraft = useCallback((d: Draft) => {
    setDrafts((list) => list.map((s) => (s.draft.id === d.id ? { draft: d, edited: true, updated_at: new Date().toISOString() } : s)))
  }, [])

  /**
   * From a draft, "Inputs" shows the inputs that draft was generated from. An empty or identical
   * form is simply (re)loaded; a form holding other inputs is only replaced after asking.
   */
  const goToInputs = async () => {
    if (screen !== 'draft' || !current) return go('form')
    const d = current.draft
    const load = () =>
      setWorking((w) => ({ ...w, profile: normalizeProfile(d.profile), language: d.language, screen: 'form' }))
    if (!hasAnyValue(working.profile) || sameProfile(working.profile, d.profile)) {
      load()
      window.scrollTo({ top: 0 })
      return
    }
    const choice = await confirm({
      title: 'Show the inputs of this draft?',
      description:
        'The form currently holds different inputs than the ones this draft was generated from. Replace the form with the draft’s inputs, or keep the current form?',
      confirmLabel: 'Use draft’s inputs',
      cancelLabel: 'Keep current form',
    })
    if (choice === null) return // dismissed: stay on the draft
    if (choice) {
      load()
      toast.success('Inputs loaded', { description: 'The form now shows the inputs this draft was generated from.' })
    } else go('form')
    window.scrollTo({ top: 0 })
  }

  const openDraft = (id: string) => {
    setWorking((w) => ({ ...w, currentDraftId: id, screen: 'draft' }))
    setHistoryOpen(false)
    window.scrollTo({ top: 0 })
  }

  const restoreInputs = async (id: string) => {
    const s = drafts.find((d) => d.draft.id === id)
    if (!s) return
    const same = JSON.stringify(s.draft.profile) === JSON.stringify(working.profile)
    if (!same && hasAnyValue(working.profile)) {
      const ok = await confirm({
        title: 'Replace the current form inputs?',
        description: 'The form will be filled with the inputs this draft was generated from. Your current inputs will be replaced.',
        confirmLabel: 'Restore inputs',
      })
      if (!ok) return
    }
    setWorking((w) => ({ ...w, profile: normalizeProfile(s.draft.profile), language: s.draft.language, currentDraftId: id, screen: 'form' }))
    setHistoryOpen(false)
    window.scrollTo({ top: 0 })
    toast.success('Inputs restored', { description: 'The form now contains the inputs of this draft.' })
  }

  const deleteDraft = async (id: string) => {
    const ok = await confirm({
      title: 'Delete this draft?',
      description: 'The draft and your edits to it will be removed from this browser. This cannot be undone.',
      confirmLabel: 'Delete',
      danger: true,
    })
    if (!ok) return
    setDrafts((list) => list.filter((d) => d.draft.id !== id))
    setWorking((w) => (w.currentDraftId === id ? { ...w, currentDraftId: null, screen: w.screen === 'draft' ? 'form' : w.screen } : w))
  }

  const newCase = async () => {
    if (hasAnyValue(working.profile) || working.screen !== 'start') {
      const ok = await confirm({
        title: 'Start a new case?',
        description: 'The current form will be cleared. Generated drafts stay available in the history.',
        confirmLabel: 'Start new case',
      })
      if (!ok) return
    }
    clearWorking()
    setWorking(initialWorking())
    window.scrollTo({ top: 0 })
  }

  const onExtracted = (r: ExtractResponse) => {
    setWorking((w) => ({ ...w, profile: normalizeProfile(r.profile), screen: 'form', currentDraftId: null }))
    window.scrollTo({ top: 0 })
    toast.success(`Extracted ${r.filled_fields.length} field${r.filled_fields.length === 1 ? '' : 's'}`, {
      description: 'Review each value — the badge next to every field shows where it came from.',
    })
  }

  // Once a case is in progress, Start is no longer a step: "New case" is the only way back.
  const steps: { id: Screen; label: string; enabled: boolean }[] = [
    ...(screen === 'start' ? [{ id: 'start' as const, label: 'Start', enabled: true }] : []),
    { id: 'form', label: 'Inputs', enabled: screen !== 'start' || hasAnyValue(working.profile) },
    { id: 'draft', label: current?.draft.kind === 'assessment' ? 'Assessment' : 'Draft', enabled: !!current },
  ]
  const goStep = (s: Screen) => (s === 'form' ? goToInputs() : go(s))
  const stepIndex = steps.findIndex((s) => s.id === screen)

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-30 h-14 border-b border-zinc-200/80 bg-white/90 backdrop-blur">
        <div className="mx-auto flex h-full max-w-7xl items-center gap-4 px-4 sm:px-6">
          <div className="flex items-center gap-2.5">
            <img src="/favicon.svg" alt="" className="size-7" />
            <span className="text-[15px] font-semibold tracking-tight">FZulG Draft Assistant</span>
          </div>

          <nav className="ml-4 hidden items-center gap-1 md:flex" aria-label="Progress">
            {steps.map((s, i) => (
              <div key={s.id} className="flex items-center gap-1">
                {i > 0 && <span className="mx-1 h-px w-5 bg-zinc-200" />}
                <button
                  type="button"
                  disabled={!s.enabled || generating}
                  onClick={() => s.id !== screen && goStep(s.id)}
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
          </nav>

          <div className="ml-auto flex items-center gap-2">
            {(health?.llm_mode === 'fake' || MOCK_MODE) && (
              <Tooltip content={MOCK_MODE ? 'Using the in-browser mock backend (?mock=1).' : 'The backend uses a fake LLM with canned responses.'}>
                <span className="hidden items-center gap-1.5 rounded-full bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800 ring-1 ring-amber-200 ring-inset sm:inline-flex">
                  <FlaskConical className="size-3.5" /> Demo mode (fake LLM)
                </span>
              </Tooltip>
            )}
            {health?.status === 'unreachable' && (
              <Tooltip content="Start the backend: uv run uvicorn fzulg.api:app --port 8000">
                <span className="inline-flex items-center gap-1.5 rounded-full bg-red-50 px-2.5 py-1 text-xs font-medium text-red-700 ring-1 ring-red-200 ring-inset">
                  <span className="size-1.5 rounded-full bg-red-500" /> Backend offline
                </span>
              </Tooltip>
            )}
            <Button variant="ghost" onClick={() => setHistoryOpen(true)} icon={<History className="size-4" />}>
              History
              {drafts.length > 0 && (
                <span className="rounded-full bg-zinc-100 px-1.5 text-[11px] text-zinc-600 tabular">{drafts.length}</span>
              )}
            </Button>
            <Button variant="secondary" onClick={newCase} disabled={generating} icon={<Plus className="size-4" />}>
              New case
            </Button>
          </div>
        </div>
      </header>

      <main>
        {screen === 'start' && (
          <StartScreen
            onManual={() => go('form')}
            onExtracted={onExtracted}
            recent={drafts}
            onOpenDraft={openDraft}
            onOpenHistory={() => setHistoryOpen(true)}
          />
        )}
        {screen === 'form' && (
          <FormScreen
            profile={working.profile}
            onProfileChange={setProfile}
            language={working.language}
            onLanguageChange={setLanguage}
            generating={generating}
            onGenerate={() => generate(working.profile, working.language, current)}
          />
        )}
        {screen === 'draft' && current && (
          <DraftScreen
            key={current.draft.id}
            stored={current}
            onChange={updateDraft}
            onBack={goToInputs}
            regenerating={generating}
            onRegenerate={() => generate(current.draft.profile, current.draft.language, current)}
          />
        )}
      </main>

      <HistoryDrawer
        open={historyOpen}
        onOpenChange={setHistoryOpen}
        drafts={drafts}
        currentId={working.currentDraftId}
        onOpen={openDraft}
        onRestore={restoreInputs}
        onDelete={deleteDraft}
      />

      {generating && <GeneratingOverlay language={working.language} />}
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
