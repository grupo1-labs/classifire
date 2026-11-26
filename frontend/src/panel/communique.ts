/** El comunicado: lo que pondría el servicio de emergencias, en una frase que se copia. Informa y no
 *  recomienda medios. Sus cifras salen del análisis, redondeadas como en un comunicado. */
import type { Analysis, Feature, Measure, NearbySettlement } from '@/api/types'
import type { AffectedRoad } from '@/capas'
import { detectsFire } from '@/map/zones'
import { formatNumber } from '@/measures/format'
import { imageTime } from '@/shell/imageTime'

/** Un núcleo a esto o menos del área quemada está «junto a ella». */
export const NEXT_TO_M = 1000
/** Los núcleos que se nombran; del resto, cuántos son. */
export const NAMES_SHOWN = 8

const CLOSING = 'Análisis automático de la imagen: verificar antes de difundir.'
const M_PER_DEGREE = 111_320

/** «26 de julio de 2026»: el del día dado tal cual, o el peninsular del instante de la toma. */
const longDate = (timeZone: string) =>
  new Intl.DateTimeFormat('es-ES', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    timeZone,
  })
const givenDay = longDate('UTC')
const peninsularDay = longDate('Europe/Madrid')
const clock = new Intl.DateTimeFormat('es-ES', {
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
  timeZone: 'Europe/Madrid',
})
const names = new Intl.ListFormat('es', { type: 'conjunction' })

/** La frase que se copia, o null si no hay hectáreas que dar; y si no, por qué (`note`). */
export interface Communique {
  text: string | null
  note: string | null
}

/** A tres cifras y nunca por debajo de la unidad: 32.877 → 32.900, 958,2 → 958, 8,84 → 9. */
export function about(value: number): string {
  const step = Math.max(1, 10 ** (Math.floor(Math.log10(Math.abs(value) || 1)) - 2))
  return formatNumber(Math.round(value / step) * step)
}

/** «Según la imagen Sentinel-2 del 26 de julio de 2026, hacia las 13:15 hora peninsular». */
function opening(analysis: Analysis): string {
  const acquisition = analysis.acquisition_date
  const when = imageTime(analysis)
  if (!acquisition || !when) return 'Según la imagen Sentinel-2, de fecha desconocida'
  if (when.instant === null)
    return `Según la imagen Sentinel-2 del ${givenDay.format(Date.parse(`${acquisition.value}T00:00:00Z`))}`
  const at = when.approximate ? 'hacia las' : 'a las'
  const day = peninsularDay.format(when.instant)
  return `Según la imagen Sentinel-2 del ${day}, ${at} ${clock.format(when.instant)} hora peninsular`
}

/** «el incendio ha afectado a unas 32.900 ha (entre 30.200 y 35.700)». */
function hectares(area: Measure): string {
  if (area.value < 0.5) return 'no se detecta área quemada'
  if (area.bound === 'lower') return `el incendio ha afectado al menos a ${about(area.value)} ha`
  const range = area.range ? ` (entre ${about(area.range[0])} y ${about(area.range[1])})` : ''
  return `el incendio ha afectado a unas ${about(area.value)} ha${range}`
}

/** «unos 638 km», con un decimal por debajo de 10 km. */
function km(meters: number): string {
  const tenths = Math.round(meters / 100) / 10
  return `unos ${tenths < 10 ? formatNumber(tenths, 1) : formatNumber(Math.round(tenths))} km`
}

/** Unos km sin «unos»: con un decimal por debajo de 10 km. */
export function kmValue(meters: number): string {
  const tenths = Math.round(meters / 100) / 10
  return tenths < 10 ? formatNumber(tenths, 1) : formatNumber(Math.round(tenths))
}

/** Distancia en m de un punto al segmento a–b, en lon/lat, con la aproximación plana de la zona. */
type LonLat = [number, number]

function toSegment([px, py]: LonLat, [ax, ay]: LonLat, [bx, by]: LonLat, mx: number): number {
  const [x1, y1, x2, y2] = [(ax - px) * mx, (ay - py) * M_PER_DEGREE, (bx - px) * mx, (by - py) * M_PER_DEGREE]
  const [dx, dy] = [x2 - x1, y2 - y1]
  const t = dx || dy ? Math.min(1, Math.max(0, -(x1 * dx + y1 * dy) / (dx * dx + dy * dy))) : 0
  return Math.hypot(x1 + t * dx, y1 + t * dy)
}

/** Un anillo del área quemada con su caja en lon/lat: la mayoría quedan lejos de cada núcleo y se saltan. */
interface Ring {
  points: LonLat[]
  box: [number, number, number, number]
}

function rings(features: Feature[]): Ring[] {
  return features.flatMap((f) =>
    f.geometry.coordinates.flat().map((points) => {
      const lons = points.map((p) => p[0])
      const lats = points.map((p) => p[1])
      return { points, box: [Math.min(...lons), Math.min(...lats), Math.max(...lons), Math.max(...lats)] }
    }),
  )
}

/** Si el punto está a `NEXT_TO_M` o menos del borde de algún anillo. */
function nextTo(point: LonLat, all: Ring[]): boolean {
  const mx = M_PER_DEGREE * Math.cos((point[1] * Math.PI) / 180)
  const [dLon, dLat] = [NEXT_TO_M / mx, NEXT_TO_M / M_PER_DEGREE]
  return all.some(
    ({ points, box: [x0, y0, x1, y1] }) =>
      point[0] >= x0 - dLon &&
      point[0] <= x1 + dLon &&
      point[1] >= y0 - dLat &&
      point[1] <= y1 + dLat &&
      points.slice(1).some((b, i) => toSegment(point, points[i]!, b, mx) <= NEXT_TO_M),
  )
}

/** Los núcleos dentro del área quemada y, después, los que están junto a ella, cada grupo en el orden del análisis. */
function affectedSettlements(analysis: Analysis): string[] {
  const settlements: NearbySettlement[] = analysis.nearby?.settlements ?? []
  const inside = settlements.filter((s) => s.in_burned_area)
  const outside = settlements.filter((s) => !s.in_burned_area)
  const features = analysis.layers.find((l) => l.kind === 'burned_area')?.contours?.lonlat?.features ?? []
  const burned = outside.length ? rings(features) : []
  const near = outside.filter((s) => nextTo(s.lonlat, burned))
  return [...inside, ...near].map((s) => s.name)
}

function settlementsSentence(all: string[]): string | null {
  if (all.length === 0) return null
  const shown = all.slice(0, NAMES_SHOWN)
  const rest = all.length - shown.length
  const list = rest > 0 ? `${shown.join(', ')} y ${formatNumber(rest)} más` : names.format(shown)
  return `Núcleos dentro del área quemada o junto a ella: ${list}.`
}

/** Las carreteras afectadas que se nombran, por su código; del resto, cuántas son. */
const ROADS_SHOWN = 6

/** «Carreteras afectadas: M-957, M-510 y 3 más.», las que tienen código; sin ninguna, nada. */
function roadsSentence(roads: AffectedRoad[]): string | null {
  const refs = roads.flatMap((r) => (r.ref ? [r.ref] : []))
  if (refs.length === 0) return null
  const shown = refs.slice(0, ROADS_SHOWN)
  const rest = refs.length - shown.length
  return `Carreteras afectadas: ${rest > 0 ? `${shown.join(', ')} y ${formatNumber(rest)} más` : names.format(shown)}.`
}

/** Sin hectáreas: llegan al situar la imagen en el mapa (o con la escala), y por qué aún no. */
function withoutScale(analysis: Analysis): string {
  const registration = analysis.extras.find((e) => e.name === 'registration')
  if (registration?.status === 'pending')
    return 'Situando la imagen en el mapa: las hectáreas llegan en cuanto termine.'
  const start = 'Sin escala, la imagen no da hectáreas. Llegan al situar la imagen en el mapa'
  if (registration?.reason && registration.status !== 'done')
    return `${start}, y no se ha podido: ${registration.reason}. También al dar los metros por píxel.`
  return `${start} o al dar los metros por píxel.`
}

/** El comunicado del análisis: la frase con hectáreas o, sin ellas, por qué. Nunca da píxeles. Sin incendio, solo lo
 *  dice: no hace falta escala para eso. Con las carreteras afectadas precalculadas del par, las nombra. */
export function communique(analysis: Analysis, roads: AffectedRoad[] | null = null): Communique {
  const layer = analysis.layers.find((l) => l.kind === 'burned_area')
  const area = layer?.measures?.area
  if (!layer || !area)
    return {
      text: null,
      note: `Sin área quemada: ${layer?.reason ?? 'el análisis no la trae.'}`,
    }
  if (!detectsFire(analysis)) return { text: null, note: `${opening(analysis)}, no se detecta ningún incendio.` }
  if (area.unit !== 'ha') return { text: null, note: withoutScale(analysis) }
  const line = layer.fire_perimeter
  const parts = line && line.parts > 1 ? `, en ${formatNumber(line.parts)} partes` : ''
  // Sin escala, la longitud iría en px: el comunicado no da píxeles.
  const perimeter = line?.length.unit === 'm' ? `Perímetro del incendio: ${km(line.length.value)}${parts}.` : null
  const sentences = [
    `${opening(analysis)}, ${hectares(area)}.`,
    perimeter,
    settlementsSentence(affectedSettlements(analysis)),
    roads && roadsSentence(roads),
    CLOSING,
  ]
  return { text: sentences.filter(Boolean).join(' '), note: null }
}
