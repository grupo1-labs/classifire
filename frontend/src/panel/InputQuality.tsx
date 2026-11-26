import type { Analysis, InputQuality as InputQualityData, QualityItem } from '@/api/types'
import { Card, CardTitle } from '@/components/ui/card'
import { imageTime } from '@/shell/imageTime'

import { Extras } from './Extras'
import { sourcesText } from './extraText'

const LABELS: Record<keyof InputQualityData, string> = {
  size: 'Tamaño',
  format: 'Formato',
  render: 'Render',
  scale: 'Escala',
  georeference: 'Georreferencia',
}

const STATUS_ICON: Record<QualityItem['status'], { icon: string; label: string; className: string }> = {
  known: { icon: '✔', label: 'conocido', className: 'text-ok' },
  approximate: { icon: '≈', label: 'aproximado', className: 'text-warning' },
  missing: { icon: '✖', label: 'falta', className: 'text-danger' },
}

function Row({ item, label }: { item: QualityItem; label: string }) {
  const status = STATUS_ICON[item.status]
  return (
    <li className="grid grid-cols-[1.25rem_auto_1fr] items-baseline gap-x-2">
      <span className={status.className} title={status.label} aria-label={status.label}>
        {status.icon}
      </span>
      <span className="text-muted-foreground">{label}</span>
      <span>{item.value ?? status.label}</span>
      {item.note && <span className="col-start-3 text-xs text-muted-foreground">{item.note}</span>}
    </li>
  )
}

/** Ficha de la entrada (R11 §5.3): qué sabemos de lo que nos dieron, qué datos externos se permiten y
 *  cómo van los extras. `stalled`: la consulta dejó de esperar a los extras pendientes. */
export function InputQuality({ analysis, stalled = false }: { analysis: Analysis; stalled?: boolean }) {
  const when = imageTime(analysis)
  // La fecha con su hora peninsular: aproximada si la hora es la de paso de Sentinel-2.
  const date: QualityItem = when
    ? {
        status: when.approximate ? 'approximate' : 'known',
        value: when.time ? `${when.date} · ${when.time} hora peninsular` : when.date,
        note: when.origin,
      }
    : { status: 'missing', value: null, note: null }
  return (
    <Card>
      <CardTitle>Ficha de la entrada</CardTitle>
      <ul className="flex flex-col gap-1.5 text-sm">
        {(Object.keys(LABELS) as (keyof InputQualityData)[]).map((key) => (
          <Row key={key} item={analysis.input_quality[key]} label={LABELS[key]} />
        ))}
        <Row item={date} label="Fecha" />
        <li className="grid grid-cols-[1.25rem_auto_1fr] items-baseline gap-x-2">
          <span />
          <span className="text-muted-foreground">Datos externos</span>
          <span>{sourcesText(analysis.external_sources)}</span>
        </li>
        <li className="grid grid-cols-[1.25rem_auto_1fr] items-baseline gap-x-2">
          <span />
          <span className="text-muted-foreground">Análisis</span>
          <span className="font-mono">
            {analysis.id} · contrato {analysis.schema_version}
          </span>
        </li>
      </ul>
      <p className="mt-2 text-xs text-muted-foreground">✔ conocido · ≈ aproximado · ✖ falta</p>
      {analysis.extras.length > 0 && (
        <>
          <p className="mt-3 mb-1.5 text-sm font-medium">Extras</p>
          <Extras extras={analysis.extras} stalled={stalled} />
        </>
      )}
    </Card>
  )
}
