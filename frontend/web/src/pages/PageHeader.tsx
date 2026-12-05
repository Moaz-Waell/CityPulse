import type { ReactNode } from 'react'

/** Page title row shared by the console pages. */
export function PageHeader({ title, actions }: { title: string; actions?: ReactNode }) {
  return (
    <div className="flex h-16 shrink-0 items-center justify-between gap-4 px-6">
      <h1 className="text-h1 text-text">{title}</h1>
      {actions ? <div className="flex items-center gap-2">{actions}</div> : null}
    </div>
  )
}
