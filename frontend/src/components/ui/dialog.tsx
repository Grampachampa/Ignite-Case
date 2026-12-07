import * as D from '@radix-ui/react-dialog'
import { X } from 'lucide-react'
import type { ReactNode } from 'react'
import { cn } from '../../lib/utils'

export function Modal({
  open,
  onOpenChange,
  title,
  description,
  children,
  footer,
  className,
  icon,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: ReactNode
  description?: ReactNode
  children?: ReactNode
  footer?: ReactNode
  className?: string
  icon?: ReactNode
}) {
  return (
    <D.Root open={open} onOpenChange={onOpenChange}>
      <D.Portal>
        <D.Overlay className="fixed inset-0 z-40 animate-fade-in bg-zinc-950/30 backdrop-blur-[2px]" />
        <D.Content
          className={cn(
            'fixed top-1/2 left-1/2 z-50 max-h-[90vh] w-[calc(100vw-2rem)] max-w-lg -translate-x-1/2 -translate-y-1/2 overflow-y-auto',
            'rounded-xl bg-white shadow-2xl ring-1 ring-zinc-900/5 focus:outline-none',
            className,
          )}
        >
          <div className="flex items-start gap-3 px-6 pt-5">
            {icon}
            <div className="min-w-0 flex-1">
              <D.Title className="text-base font-semibold text-zinc-900">{title}</D.Title>
              {description ? (
                <D.Description asChild>
                  <div className="mt-1 text-sm leading-relaxed text-zinc-500">{description}</div>
                </D.Description>
              ) : (
                <D.Description className="sr-only">{typeof title === 'string' ? title : 'Dialog'}</D.Description>
              )}
            </div>
            <D.Close className="-mt-1 -mr-2 rounded-md p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700" aria-label="Close">
              <X className="size-4" />
            </D.Close>
          </div>
          {children && <div className="px-6 pt-4 pb-1">{children}</div>}
          {footer && <div className="mt-4 flex justify-end gap-2 border-t border-zinc-100 bg-zinc-50/60 px-6 py-3.5 rounded-b-xl">{footer}</div>}
          {!footer && <div className="h-5" />}
        </D.Content>
      </D.Portal>
    </D.Root>
  )
}

export function Sheet({
  open,
  onOpenChange,
  title,
  description,
  children,
  headerActions,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: ReactNode
  description?: ReactNode
  children: ReactNode
  headerActions?: ReactNode
}) {
  return (
    <D.Root open={open} onOpenChange={onOpenChange}>
      <D.Portal>
        <D.Overlay className="fixed inset-0 z-40 animate-fade-in bg-zinc-950/20" />
        <D.Content className="fixed inset-y-0 right-0 z-50 flex w-full max-w-md animate-slide-in flex-col bg-white shadow-2xl ring-1 ring-zinc-900/5 focus:outline-none">
          <div className="flex items-start gap-3 border-b border-zinc-100 px-5 py-4">
            <div className="min-w-0 flex-1">
              <D.Title className="text-base font-semibold">{title}</D.Title>
              <D.Description className={description ? 'mt-0.5 text-sm text-zinc-500' : 'sr-only'}>
                {description ?? 'Panel'}
              </D.Description>
            </div>
            {headerActions}
            <D.Close className="rounded-md p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700" aria-label="Close">
              <X className="size-4" />
            </D.Close>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto">{children}</div>
        </D.Content>
      </D.Portal>
    </D.Root>
  )
}
