/** Los núcleos cercanos en la columna y en la ficha: su orden en la lista y sus textos. La distancia y
 *  el rumbo salen del punto más próximo del frente activo: son un dato de la imagen, no una predicción. Lo que dice la
 *  propagación potencial es la hora de llegada. */
import type { NearbySettlement } from '@/api/types'
import type { Propagation } from '@/capas'
import { compass } from '@/map/nearby'
import { formatNumber } from '@/measures/format'

/** Los índices de los núcleos (en el orden del análisis) en el de la lista: primero los que están dentro
 *  del área quemada; después, en lo modelado, los alcanzados hasta el paso (`threatened`, de `threatenedBy`), por hora
 *  de llegada; y el resto, del más cercano al más lejano. La distancia no se recalcula en lo modelado. */
export function settlementOrder(settlements: NearbySettlement[], threatened: (number | null)[] = []): number[] {
  const indices = settlements.map((_, i) => i)
  const inside = indices.filter((i) => settlements[i]!.in_burned_area)
  const reached = indices.filter((i) => threatened[i] != null).sort((a, b) => threatened[a]! - threatened[b]!)
  const rest = indices
    .filter((i) => !settlements[i]!.in_burned_area && threatened[i] == null)
    .sort((a, b) => settlements[a]!.distance.value - settlements[b]!.distance.value)
  return [...inside, ...reached, ...rest]
}

/** Los minutos desde la imagen hasta que el fuego modelado llega a cada núcleo, en el orden del análisis (0 si ya
 *  ardía; null si no llega en el tiempo modelado o no hay propagación). La propagación precalculada los da en ese orden, y
 *  la web solo usa la de este mismo análisis (`usePrecomputed`). */
export const arrivals = (settlements: NearbySettlement[], propagation: Propagation | null): (number | null)[] =>
  settlements.map((_, i) => propagation?.settlements[i]?.arrival_min ?? null)

/** Los núcleos amenazados hasta `hours` horas modeladas (glosario; en la pantalla, «alcanzados»): su llegada, si es de
 *  más de 0 hasta esas horas; null los demás. Los de dentro del área quemada no lo son: ya ardían. */
export const threatenedBy = (settlements: NearbySettlement[], minutes: (number | null)[], hours: number) =>
  settlements.map((s, i) => {
    const t = minutes[i] ?? null
    return !s.in_burned_area && t !== null && t > 0 && t <= hours * 60 ? t : null
  })

const oneDecimal = new Intl.NumberFormat('es-ES', { minimumFractionDigits: 1, maximumFractionDigits: 1 })

/** «0,8 km» o «3,0 km», con un decimal por debajo de 10 km; «12 km». */
export function kmRounded(meters: number): string {
  const tenths = Math.round(meters / 100) / 10
  return `${tenths < 10 ? oneDecimal.format(tenths) : formatNumber(Math.round(tenths))} km`
}

/** «880 m» por debajo de 1 km, de 10 en 10; si no, en km, como `kmRounded`: «1,2 km», «12 km». */
export function distanceText(meters: number): string {
  const tens = Math.round(meters / 10) * 10
  return tens < 1000 ? `${formatNumber(tens)} m` : kmRounded(meters)
}

const COMPASS_NAME: Record<string, string> = {
  N: 'norte',
  NE: 'noreste',
  E: 'este',
  SE: 'sureste',
  S: 'sur',
  SO: 'suroeste',
  O: 'oeste',
  NO: 'noroeste',
}

/** «al oeste del frente activo · 282°». */
export function bearingText(degrees: number): string {
  return `al ${COMPASS_NAME[compass(degrees)]} del frente activo · ${formatNumber(Math.round(degrees))}°`
}
