import type { Extra } from '@/api/types'

import { extraLine } from './extraText'

const STATUS_ICON: Record<Extra['status'] | 'stalled', { icon: string; className: string }> = {
  pending: { icon: '⋯', className: 'text-muted-foreground' },
  stalled: { icon: '⚠', className: 'text-warning' },
  done: { icon: '✔', className: 'text-ok' },
  not_applicable: { icon: '–', className: 'text-muted-foreground' },
  failed: { icon: '✖', className: 'text-danger' },
}

/** Los extras del análisis (ADR 0008): mientras llegan, en gerundio; después, su estado y su motivo.
 *  `stalled`: la consulta dejó de esperar a los que siguen pendientes. */
export function Extras({ extras, stalled }: { extras: Extra[]; stalled: boolean }) {
  return (
    <ul className="flex flex-col gap-1.5 text-sm">
      {extras.map((extra) => {
        const status = STATUS_ICON[extra.status === 'pending' && stalled ? 'stalled' : extra.status]
        return (
          <li key={extra.name} className="grid grid-cols-[1.25rem_1fr] items-baseline gap-x-2">
            <span className={status.className} aria-hidden>
              {status.icon}
            </span>
            <span>{extraLine(extra, stalled)}</span>
          </li>
        )
      })}
    </ul>
  )
}
