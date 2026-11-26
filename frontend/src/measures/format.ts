import type { FirePerimeter, IntensityClass, LayerKind, Level, Measure, Unit } from '@/api/types'

const UNIT_LABEL: Record<Unit, string> = { px: 'px', px2: 'px²', m: 'm', ha: 'ha' }

export const KIND_LABEL: Record<LayerKind, string> = {
  active_fire: 'Fuego activo',
  burned_area: 'Área quemada',
  smoke: 'Humo',
}

/** Nombre del nivel en la interfaz (R11 §5.1): alto, medio, bajo en fuego; probable, posible en quemado. El humo no
 *  tiene niveles: todo él es la zona potencialmente oculta (GLOSSARY). */
export function levelLabel(kind: LayerKind, level: Level): string {
  if (kind === 'smoke') return 'zona potencialmente oculta'
  if (kind === 'burned_area') return level === 'high' ? 'probable' : level === 'nominal' ? 'posible' : 'bajo'
  return { high: 'alto', nominal: 'medio', low: 'bajo' }[level]
}

/** Los rótulos del área acumulada de cada nivel de la capa, del más seguro al menos: cada uno cuenta también los
 *  anteriores ("alto", "alto o medio", "alto, medio o bajo"). */
export function cumulativeLevelLabels(kind: LayerKind, levels: Level[]): string[] {
  return cumulative(levels.map((level) => levelLabel(kind, level)))
}

/** Nombre de cada clase de intensidad relativa (R03). No son niveles: dicen cuánto arde, no cuánto nos fiamos. */
const INTENSITY_LABEL: Record<IntensityClass, string> = { high: 'alta', medium: 'media', low: 'baja' }

/** Los rótulos del área acumulada de cada clase, de la más intensa a la menos: "alta", "alta o media"… */
export function cumulativeIntensityLabels(classes: IntensityClass[]): string[] {
  return cumulative(classes.map((name) => INTENSITY_LABEL[name]))
}

/** El título de la lista de los trozos más intensos: "El trozo más intenso", "Los 5 trozos más intensos". Sin clases
 *  de intensidad van solo por tamaño, y lo dice: "Los 3 trozos más grandes". */
export function mostIntenseTitle(count: number, bySize: boolean): string {
  const adjective = bySize ? 'grande' : 'intenso'
  return count === 1 ? `El trozo más ${adjective}` : `Los ${formatNumber(count)} trozos más ${adjective}s`
}

function cumulative(labels: string[]): string[] {
  const list = new Intl.ListFormat('es-ES', { type: 'disjunction' })
  return labels.map((_, i) => list.format(labels.slice(0, i + 1)))
}

/** Los decimales de una cifra en hectáreas o en kilómetros: ninguno desde 100, uno desde 1 y dos por debajo. */
function magnitudeDecimals(value: number): number {
  return Math.abs(value) >= 100 ? 0 : Math.abs(value) >= 1 ? 1 : 2
}

function decimals(value: number, unit: Unit): number {
  if (unit === 'px' || unit === 'px2' || unit === 'm') return 0
  return magnitudeDecimals(value)
}

/** Número en castellano con separador de miles siempre (19.147, también 9.586). */
export function formatNumber(value: number, digits = 0): string {
  return new Intl.NumberFormat('es-ES', {
    maximumFractionDigits: digits,
    minimumFractionDigits: 0,
    useGrouping: 'always',
  }).format(value)
}

/** Una medida con su unidad y su horquilla o su cota: "19.147 ha (15.804–23.016)", "≥ 3 ha". */
export function formatMeasure(measure: Measure): string {
  return formatScaled(measure, 1, UNIT_LABEL[measure.unit], decimals(measure.value, measure.unit))
}

/** La medida dividida por `divisor`, en `unit` y con `digits` decimales, con su horquilla o su cota. */
function formatScaled(measure: Measure, divisor: number, unit: string, digits: number): string {
  const prefix = measure.bound === 'lower' ? '≥ ' : measure.bound === 'upper' ? '≤ ' : ''
  const text = `${prefix}${formatNumber(measure.value / divisor, digits)} ${unit}`
  if (!measure.range) return text
  const [min, max] = measure.range
  return `${text} (${formatNumber(min / divisor, digits)}–${formatNumber(max / divisor, digits)})`
}

/** El perímetro del incendio, como lo diría un comunicado: su longitud en km (en px sin escala), con la horquilla de
 *  mover la línea 1 px y sin cota, porque la línea está definida, y cuántas partes rodea: "638 km (613–640), 12
 *  partes". */
export function formatFirePerimeter(line: Pick<FirePerimeter, 'length' | 'parts'>): string {
  const { length } = line
  const km = length.value / 1000
  const text = length.unit === 'm' ? formatScaled(length, 1000, 'km', magnitudeDecimals(km)) : formatMeasure(length)
  return `${text}, ${line.parts === 1 ? '1 parte' : `${formatNumber(line.parts)} partes`}`
}

const shortDay = new Intl.DateTimeFormat('es-ES', { day: 'numeric', month: 'short', timeZone: 'UTC' })
const peninsularTime = new Intl.DateTimeFormat('es-ES', {
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
  timeZone: 'Europe/Madrid',
})

/** El día de una fecha AAAA-MM-DD, corto: "23 jul". */
export function formatDay(date: string): string {
  return shortDay.format(Date.parse(`${date}T00:00:00Z`))
}

/** El día y, si se sabe, la hora peninsular de una toma: "23 jul, 13:10". */
export function formatTaken(date: string, utc: string | undefined): string {
  return utc ? `${formatDay(date)}, ${peninsularTime.format(Date.parse(`${date}T${utc}Z`))}` : formatDay(date)
}
