import type { Analysis, ExternalSource } from '@/api/types'
import { IS_STATIC } from '@/data/mode'
import { windAt } from '@/map/wind/wind'

import { latLonText, mgrsText } from './coordinates'
import { type LngLat, useCursor, useCursorWindSource } from './cursor'

/** Cómo se cita cada fuente externa. La biblioteca de referencia y la escena anterior son escenas Sentinel-2, que ya
 *  se citan siempre. Copernicus EMS ya no se enseña en la web: es la verdad de la validación. */
const SOURCE_CREDIT: Record<ExternalSource, string | null> = {
  reference_library: null,
  basemap: 'PNOA © IGN',
  ems: null,
  settlements: 'Núcleos © IGN · INE',
  previous_scene: null,
}

function credits(analysis: Analysis | null, roads: boolean): string {
  const external = (analysis?.external_sources ?? []).map((s) => SOURCE_CREDIT[s]).filter((c) => c !== null)
  const city = analysis?.context_layers?.some((c) => c.kind === 'urban' && c.status === 'ok')
  return ['Sentinel-2 (ESA/Copernicus)', ...external, ...(city || roads ? ['© OpenStreetMap'] : [])].join(' · ')
}

interface StatusBarProps {
  /** El análisis abierto, o null. */
  analysis: Analysis | null
  /** Abre la ayuda de los atajos. */
  onHelp?: () => void
  /** La URL pública, que solo enseña resultados precalculados. */
  isStatic?: boolean
  /** Si se enseñan las carreteras afectadas, de OpenStreetMap. */
  roads?: boolean
}

/** El viento bajo el cursor: su velocidad y de dónde viene, a 10 m y, con su capa encendida, a ~1.500 m. Va
 *  en el pie, alineado a la izquierda, y no en la leyenda, que se centra y cambiaba de ancho al mover el ratón. */
function CursorWind({ cursor }: { cursor: LngLat | null }) {
  const source = useCursorWindSource()
  if (!cursor || !source) return null
  const parts = source.levels.flatMap((level) => {
    const reading = windAt(source.grid, cursor.lng, cursor.lat, level)
    if (!reading) return []
    const label = level === 'ground' ? 'viento' : 'a ~1.500 m'
    return [`${label} ${Math.round(reading.speed)} km/h del ${reading.from}`]
  })
  if (!parts.length) return null
  return (
    <span className="cursor-wind whitespace-pre" title="El viento bajo el cursor (ECMWF IFS, Open-Meteo)">
      {parts.join(' · ')}
    </span>
  )
}

/** El pie de la pantalla, como `#b-pie` de la maqueta del cliente final: dónde se procesa, dónde está el cursor
 *  sobre el mapa (MGRS y lat/lon), qué análisis está abierto con su contrato, las fuentes y «? atajos». */
export function StatusBar({ analysis, onHelp, isStatic = IS_STATIC, roads = false }: StatusBarProps) {
  const cursor = useCursor()
  return (
    <footer className="footer glass">
      <span className={`offline ${isStatic ? 'public' : ''}`}>
        <i aria-hidden />
        {isStatic ? 'Versión web' : 'Sin conexión · procesado en este equipo'}
      </span>
      <span className="whitespace-pre" title="El cursor sobre el mapa: MGRS y latitud y longitud">
        {cursor ? `${mgrsText(cursor.lng, cursor.lat)} · ${latLonText(cursor.lng, cursor.lat)}` : '—'}
      </span>
      <CursorWind cursor={cursor} />
      {/* Sin el identificador del análisis ni su contrato, que no son para el cliente final: están en la ficha de la
          entrada. Así caben las fuentes. */}
      <span className="right">{credits(analysis, roads)}</span>
      {onHelp && (
        <button
          type="button"
          className="keys"
          title="Atajos de teclado (?)"
          onClick={onHelp}
        >
          <kbd>?</kbd> atajos
        </button>
      )}
    </footer>
  )
}
