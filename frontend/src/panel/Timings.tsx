import type { Timings as TimingsData } from '@/api/types'
import { Card, CardTitle } from '@/components/ui/card'

import { formatSeconds, timingRows } from './format'

/** Tiempo del resultado básico y su desglose por etapa (ADR 0007). */
export function Timings({ timings }: { timings: TimingsData }) {
  return (
    <Card>
      <CardTitle>Tiempos</CardTitle>
      <p className="mb-2 text-sm">
        Analizado en <strong className="text-base">{formatSeconds(timings.total)}</strong>
      </p>
      <ul className="flex flex-col gap-1 text-xs">
        {timingRows(timings).map((row) => (
          <li key={row.label} className="grid grid-cols-[5.5rem_1fr_3.5rem] items-center gap-2">
            <span className="text-muted-foreground">{row.label}</span>
            <span className="h-1.5 bg-muted">
              <span className="block h-full bg-primary" style={{ width: `${Math.round(row.share * 100)}%` }} />
            </span>
            <span className="text-right tabular-nums">{formatSeconds(row.seconds)}</span>
          </li>
        ))}
      </ul>
    </Card>
  )
}
