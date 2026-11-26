import type { Analysis, Measure, NewBurnedArea as NewBurnedAreaData } from '@/api/types'
import { compass } from '@/map/nearby'

import { formatMeasure, formatTaken } from './format'

/** Un área sin su horquilla: "36,9 ha". */
const areaText = (area: Measure) => formatMeasure({ ...area, range: null, bound: null })

function Figures({ data }: { data: NewBurnedAreaData }) {
  const { measures, unseen, direction, previous_scene: previous } = data
  const taken = previous.acquisition_date
  const unseenShown = unseen.area.value > 0
  return (
    <>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5">
        <dt className="text-muted-foreground">Área</dt>
        <dd>{formatMeasure(measures.area)}</dd>
        <dt className="text-muted-foreground">Desde</dt>
        <dd title={`Sentinel-2 del ${taken.value}${taken.time ? `, ${taken.time.utc} UTC` : ''}: ${previous.name}`}>
          {formatTaken(taken.value, taken.time?.utc)}
        </dd>
        {unseenShown && (
          <>
            <dt className="text-muted-foreground">Sin ver entonces</dt>
            <dd>{formatMeasure(unseen.area)}</dd>
          </>
        )}
        {direction && (
          <>
            <dt className="text-muted-foreground">Rumbo</dt>
            <dd title={`${Math.round(direction.toward_deg)}°: del centro de lo que ya ardía al de lo nuevo`}>
              hacia el {compass(direction.toward_deg)}
            </dd>
          </>
        )}
      </dl>
      {unseenShown && (
        <p className="mt-1 text-xs text-muted-foreground">
          Sin ver entonces, puede ser nuevo o no: {areaText(unseen.no_data_area)} sin dato y{' '}
          {areaText(unseen.cloud_area)} bajo nubes o humo.
        </p>
      )}
    </>
  )
}

/** El área nueva desde la escena anterior, en las medidas: su superficie con la horquilla, desde cuándo, lo
 *  que entonces no se vio y hacia dónde ha crecido. Mientras su extra se ejecuta, lo dice; si no aplica o ha fallado,
 *  por qué. Sin permiso para la escena anterior, no se enseña. `stalled`: la consulta dejó de esperar. */
export function NewBurnedArea({ analysis, stalled = false }: { analysis: Analysis; stalled?: boolean }) {
  const extra = analysis.extras.find((e) => e.name === 'new_burned_area')
  if (!extra || !analysis.external_sources?.includes('previous_scene')) return null
  return (
    <div>
      <h3 className="font-medium">Área nueva</h3>
      {analysis.new_burned_area ? (
        <Figures data={analysis.new_burned_area} />
      ) : extra.status === 'pending' ? (
        <p className="text-muted-foreground">
          {stalled ? 'Sin respuesta' : 'Midiendo el área nueva desde la escena anterior…'}
        </p>
      ) : (
        // Tal cual: si falta la escena, acaba en el comando que la baja, sin punto que se copie con él.
        <p className="wrap-anywhere text-muted-foreground">
          {extra.status === 'failed' ? 'Ha fallado' : 'No aplica'}: {extra.reason}
        </p>
      )}
    </div>
  )
}
