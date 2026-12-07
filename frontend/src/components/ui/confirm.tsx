import { AlertTriangle, HelpCircle } from 'lucide-react'
import type { ReactNode } from 'react'
import { createContext, useCallback, useContext, useRef, useState } from 'react'
import { Button } from './button'
import { Modal } from './dialog'

export interface ConfirmOptions {
  title: string
  description?: ReactNode
  confirmLabel?: string
  cancelLabel?: string
  danger?: boolean
}

/** Resolves true (confirm button), false (cancel button) or null (dismissed with Esc / overlay click). */
type ConfirmFn = (o: ConfirmOptions) => Promise<boolean | null>
const Ctx = createContext<ConfirmFn>(async () => null)

export function ConfirmProvider({ children }: { children: ReactNode }) {
  const [opts, setOpts] = useState<ConfirmOptions | null>(null)
  const resolver = useRef<((v: boolean | null) => void) | null>(null)

  const confirm = useCallback<ConfirmFn>((o) => {
    resolver.current?.(null)
    setOpts(o)
    return new Promise<boolean | null>((resolve) => {
      resolver.current = resolve
    })
  }, [])

  const close = (v: boolean | null) => {
    resolver.current?.(v)
    resolver.current = null
    setOpts(null)
  }

  return (
    <Ctx.Provider value={confirm}>
      {children}
      <Modal
        open={!!opts}
        onOpenChange={(o) => !o && close(null)}
        title={opts?.title ?? ''}
        description={opts?.description}
        icon={
          <div
            className={
              opts?.danger
                ? 'grid size-9 shrink-0 place-items-center rounded-full bg-red-50 text-red-600'
                : 'grid size-9 shrink-0 place-items-center rounded-full bg-brand-50 text-brand-600'
            }
          >
            {opts?.danger ? <AlertTriangle className="size-4.5" /> : <HelpCircle className="size-4.5" />}
          </div>
        }
        footer={
          <>
            <Button variant="secondary" onClick={() => close(false)}>
              {opts?.cancelLabel ?? 'Cancel'}
            </Button>
            <Button variant={opts?.danger ? 'danger' : 'primary'} onClick={() => close(true)} autoFocus>
              {opts?.confirmLabel ?? 'Confirm'}
            </Button>
          </>
        }
      />
    </Ctx.Provider>
  )
}

// oxlint-disable-next-line react/only-export-components
export const useConfirm = () => useContext(Ctx)
