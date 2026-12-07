import type { HTMLAttributes } from 'react'
import { cn } from '../../lib/utils'

export function Card({ className, ...rest }: HTMLAttributes<HTMLDivElement>) {
  return <div className={cn('rounded-xl bg-white shadow-xs ring-1 ring-zinc-900/[0.07]', className)} {...rest} />
}

export function Alert({
  tone = 'amber',
  className,
  ...rest
}: HTMLAttributes<HTMLDivElement> & { tone?: 'amber' | 'red' | 'blue' | 'neutral' }) {
  const tones = {
    amber: 'bg-amber-50 text-amber-900 ring-amber-200/80',
    red: 'bg-red-50 text-red-800 ring-red-200/80',
    blue: 'bg-sky-50 text-sky-900 ring-sky-200/80',
    neutral: 'bg-zinc-50 text-zinc-700 ring-zinc-200',
  }
  return <div role="alert" className={cn('rounded-lg px-3 py-2.5 text-[13px] leading-relaxed ring-1 ring-inset', tones[tone], className)} {...rest} />
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn('animate-pulse rounded bg-zinc-200/70', className)} />
}
