/** Las carreteras afectadas en la columna, la ficha y la búsqueda: sus textos, como `ESTADO` y `CLASES` de la
 *  maqueta del cliente final. Vienen precalculadas por par (`capas/carreteras.json`), con sus estados ya
 *  decididos (`states`). «La corta el perímetro» dice dónde cruza la línea, no si está cerrada al tráfico: eso lo deciden
 *  los servicios de emergencia. */
import type { AffectedRoad, RoadState } from '@/capas'
import { formatNumber } from '@/measures/format'

import { distanceText, kmRounded } from './settlements'

/** La clase de OSM (`highway`, sin `_link`), en palabras. */
const CLASS_TEXT: Record<string, string> = {
  motorway: 'autopista o autovía',
  trunk: 'troncal',
  primary: 'primaria',
  secondary: 'secundaria',
  tertiary: 'terciaria',
  unclassified: 'local', // «sin clasificar» se confunde con la marca de clasificación
}

export const roadClassText = (road: AffectedRoad) => CLASS_TEXT[road.road_class] ?? road.road_class

/** Lo que dice cada estado de una carretera, al pasar por encima de su cifra. */
export function roadStateText(road: AffectedRoad, state: RoadState): string {
  if (state === 'near_active_fire')
    return `junto al fuego activo, a ${road.active_fire_distance_m === null ? '—' : distanceText(road.active_fire_distance_m)}`
  if (state === 'crosses_fire_perimeter')
    return `la corta el perímetro${road.crossings > 1 ? ` (${formatNumber(road.crossings)} cortes)` : ''}`
  return `${kmRounded(road.burned_length_m)} en el área quemada`
}

/** «M-501 Autovía de los Pantanos»: su código y su nombre, lo que tenga. */
export const roadName = (road: AffectedRoad) => [road.ref, road.name].filter(Boolean).join(' ') || roadClassText(road)
