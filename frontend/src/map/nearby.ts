/** Qué hay cerca del frente activo en la web: el rumbo en ocho puntos, que comparten la columna, el parte y el
 *  mapa, y qué núcleos llevan rótulo en el mapa. El orden y los textos de la lista van en `panel/settlements.ts`
 * Y el mapa los usa también. */
import type { NearbySettlement } from '@/api/types'

/** Los ocho rumbos, desde el norte y en sentido horario. */
const COMPASS = ['N', 'NE', 'E', 'SE', 'S', 'SO', 'O', 'NO'] as const

/** El rumbo en uno de los ocho puntos: "NO" para 312°. */
export function compass(degrees: number): string {
  return COMPASS[Math.round(degrees / 45) % 8] ?? 'N'
}

/** Cuántos núcleos llevan rótulo por su puesto en la lista, y desde qué habitantes y hasta qué distancia lo llevan
 *  también los demás: en el ordenador y en el móvil, como la maqueta del cliente final. */
const LABELED = { desktop: { first: 8, people: 2000, withinM: 8000 }, mobile: { first: 4, people: 2000, withinM: 5000 } }

/** Si un núcleo lleva rótulo en el mapa: los ocho primeros de la lista (cuatro en el móvil) y los de 2.000 hab o más a
 *  8 km o menos (5 km en el móvil). Los demás, solo el rombo. MapLibre aparta los que chocan, por su puesto. */
export function labelCandidate(settlement: NearbySettlement, rank: number, mobile: boolean): boolean {
  const { first, people, withinM } = mobile ? LABELED.mobile : LABELED.desktop
  return rank < first || ((settlement.population ?? 0) >= people && settlement.distance.value <= withinM)
}
