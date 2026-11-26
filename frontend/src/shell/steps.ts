/** La línea de tiempo del bloque de abajo, como `pasos()` de la maqueta del cliente final: los días anteriores
 *  del mismo incendio (observados: nuestro análisis de cada escena), la imagen del par, que es
 *  la que abre, y las horas modeladas desde ella (la propagación potencial). Sin días ni propagación, no hay línea de
 *  tiempo. */
import type { Propagation, Timeline } from '@/capas'

/** Un paso: un día anterior (`day`, AAAA-MM-DD, como `Timeline.days[].date`), la imagen del par o unas horas modeladas
 *  desde ella. Es la prop `step` de MapView: `{ kind: 'day' | 'image' | 'model'; day?: string; hours?: number }`. */
export type Step = { kind: 'day'; day: string } | { kind: 'image' } | { kind: 'model'; hours: number }

/** Lo que la línea de tiempo cambia en la columna: el paso elegido, la propagación y los días anteriores precalculados
 *  del par, los minutos hasta que el fuego modelado llega a cada núcleo (en el orden del análisis) y si el par
 *  es uno oficial del reto. */
export interface StepContext {
  step: Step
  propagation: Propagation | null
  timeline: Timeline | null
  arrivals: (number | null)[]
  official: boolean
}

const MONTHS = ['ENE', 'FEB', 'MAR', 'ABR', 'MAY', 'JUN', 'JUL', 'AGO', 'SEP', 'OCT', 'NOV', 'DIC']

/** Los pasos del par: `imageDate` es la fecha de la imagen (AAAA-MM-DD), o null si no se sabe. */
export function timelineSteps(
  timeline: Timeline | null,
  propagation: Propagation | null,
  imageDate: string | null,
): Step[] {
  const days = (timeline?.days ?? []).filter((d) => imageDate === null || d.date < imageDate)
  const hours = propagation?.hours ?? []
  if (!days.length && !hours.length) return []
  return [
    ...days.map((d): Step => ({ kind: 'day', day: d.date })),
    { kind: 'image' },
    ...hours.map((h): Step => ({ kind: 'model', hours: h })),
  ]
}

/** «24 JUL», del día tal cual (AAAA-MM-DD). */
const dayLabel = (date: string) => `${date.slice(8, 10)} ${MONTHS[Number(date.slice(5, 7)) - 1]}`

/** Lo que dice el paso en la línea de tiempo: «16 JUL», «26 JUL» (la imagen, o «IMAGEN» sin fecha) o «+3 H». */
export function stepLabel(step: Step, imageDate: string | null): string {
  if (step.kind === 'day') return dayLabel(step.day)
  if (step.kind === 'model') return `+${step.hours} H`
  return imageDate ? dayLabel(imageDate) : 'IMAGEN'
}

/** «24 jul», del día tal cual (AAAA-MM-DD), como en el texto. */
export const dayText = (date: string) => `${Number(date.slice(8, 10))} ${MONTHS[Number(date.slice(5, 7)) - 1]!.toLowerCase()}`

/** «par oficial» o «par»: el de la imagen, en el texto. */
export const pairText = (official: boolean) => (official ? 'par oficial' : 'par')

const ZONE = 'Europe/Madrid'
const clock = new Intl.DateTimeFormat('es-ES', { hour: '2-digit', minute: '2-digit', hourCycle: 'h23', timeZone: ZONE })
const dayOfMonth = new Intl.DateTimeFormat('es-ES', { day: 'numeric', timeZone: ZONE })

/** La hora peninsular a `minutes` del inicio del modelo (`start`, en ISO), con lo que vaya detrás (`unit`, p. ej.
 *  « h. pen.») y, si ya es otro día, el día: «21:08», «05:06 del 27» o «13:15 h. pen. del 27». Sin un inicio válido,
 *  «—». */
export function modelTimeText(start: string, minutes: number, unit = ''): string {
  const from = Date.parse(start)
  if (Number.isNaN(from)) return '—'
  const at = from + minutes * 60_000
  const day = dayOfMonth.format(at)
  return `${clock.format(at)}${unit}${day === dayOfMonth.format(from) ? '' : ` del ${day}`}`
}
