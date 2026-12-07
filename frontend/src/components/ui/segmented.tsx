import { cn } from '../../lib/utils'

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  className,
  invalid,
  ariaLabel,
}: {
  value: T
  options: { value: T; label: string }[]
  onChange: (v: T) => void
  className?: string
  invalid?: boolean
  ariaLabel?: string
}) {
  return (
    <div
      role="radiogroup"
      aria-label={ariaLabel}
      className={cn(
        'inline-flex rounded-lg bg-zinc-100 p-0.5 ring-1 ring-inset',
        invalid ? 'ring-amber-300 bg-amber-50/60' : 'ring-zinc-200/70',
        className,
      )}
    >
      {options.map((o) => {
        const active = o.value === value
        return (
          <button
            key={o.value}
            type="button"
            role="radio"
            aria-checked={active}
            onClick={() => onChange(o.value)}
            className={cn(
              'h-8 flex-1 rounded-md px-3.5 text-[13px] font-medium whitespace-nowrap transition-all',
              'focus-visible:outline-2 focus-visible:outline-brand-500',
              active ? 'bg-white text-zinc-900 shadow-sm ring-1 ring-zinc-900/5' : 'text-zinc-500 hover:text-zinc-800',
            )}
          >
            {o.label}
          </button>
        )
      })}
    </div>
  )
}
