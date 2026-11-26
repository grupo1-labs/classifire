import type { AcquisitionDate, AcquisitionTime, Analysis } from '@/api/types'

/** La hora peninsular, la de invierno o la de verano según el día. */
const ZONE = 'Europe/Madrid'
const MINUTE = 60_000
const HOUR = 60 * MINUTE
const DAY = 24 * HOUR

const local = new Intl.DateTimeFormat('es-ES', {
  timeZone: ZONE,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
})

const DATE_ORIGIN: Record<AcquisitionDate['source'], string> = {
  declared: 'declarada',
  file: 'de los metadatos',
}

/** Cuándo se tomó la imagen. */
export interface ImageTimeText {
  /** "24 . 07 . 2026" */
  date: string
  /** "24.07.2026": el día, corto, como en las fichas y en la columna. */
  day: string
  /** "13:20", sin el ≈ de la hora de paso; null sin hora. */
  clock: string | null
  /** En hora peninsular: "13:20", o "≈ 13:15" si es la de paso de Sentinel-2; null sin hora. */
  time: string | null
  /** La hora es la de paso de Sentinel-2, no la de la imagen. */
  approximate: boolean
  /** La hora UTC y de dónde salen la fecha y la hora. */
  origin: string
  /** El instante de la imagen al minuto, como se enseña, en ms; null sin hora. */
  instant: number | null
}

function timeOrigin({ source }: AcquisitionTime, located: boolean): string {
  if (source === 'file') return 'de los metadatos'
  if (source === 'declared') return 'declarada'
  return located
    ? 'la de paso de Sentinel-2 por la zona, al cuarto de hora'
    : 'la de paso de Sentinel-2 por Madrid, al cuarto de hora: sin coordenadas, no se sabe la zona'
}

/** Cuándo se tomó la imagen del análisis, o null si nadie sabe la fecha. */
export function imageTime(analysis: Analysis): ImageTimeText | null {
  const acquisition = analysis.acquisition_date
  if (!acquisition) return null
  const dateOrigin = `Fecha ${DATE_ORIGIN[acquisition.source]}.`
  const hour = acquisition.time
  if (!hour) {
    const [year, month, day] = acquisition.value.split('-')
    const date = `${day} . ${month} . ${year}`
    const short = `${day}.${month}.${year}`
    return { date, day: short, clock: null, time: null, approximate: false, origin: `${dateOrigin} Sin hora.`, instant: null }
  }
  // Al minuto, como se enseña: así la edad cuadra con la hora que se lee.
  const instant = Math.round(Date.parse(`${acquisition.value}T${hour.utc}Z`) / MINUTE) * MINUTE
  const part = Object.fromEntries(local.formatToParts(instant).map((p) => [p.type, p.value]))
  const approximate = hour.source === 'approximate'
  const mark = approximate ? '≈ ' : ''
  const utc = new Date(instant).toISOString().slice(11, 16)
  return {
    date: `${part.day} . ${part.month} . ${part.year}`,
    day: `${part.day}.${part.month}.${part.year}`,
    clock: `${part.hour}:${part.minute}`,
    time: `${mark}${part.hour}:${part.minute}`,
    approximate,
    origin: `${dateOrigin} Hora: ${mark}${utc} UTC, ${timeOrigin(hour, analysis.georeference != null)}.`,
    instant,
  }
}

/** "2 h 40 min", "40 min" o "3 días": minutos, horas o días, hacia abajo. */
function elapsed(ms: number): string {
  if (ms < MINUTE) return 'menos de 1 min'
  if (ms < HOUR) return `${Math.floor(ms / MINUTE)} min`
  if (ms < DAY) {
    const minutes = Math.floor((ms % HOUR) / MINUTE)
    return `${Math.floor(ms / HOUR)} h${minutes ? ` ${minutes} min` : ''}`
  }
  const days = Math.floor(ms / DAY)
  return days === 1 ? '1 día' : `${days} días`
}

/** Cuánto hace que se tomó la imagen a la hora `now` del equipo: "hace 2 h 40 min", con ≈ si la hora es
 *  aproximada (salvo en días, donde no cambia nada); null sin hora o si el reloj va antes que la imagen. */
export function imageAge(when: ImageTimeText, now: Date): string | null {
  if (when.instant === null) return null
  const ago = now.getTime() - when.instant
  if (ago < 0) return null
  return `hace ${when.approximate && ago >= MINUTE && ago < DAY ? '≈ ' : ''}${elapsed(ago)}`
}
