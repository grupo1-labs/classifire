/** Los textos de las zonas del incendio en la columna, la ficha y la búsqueda. */
import type { Measure } from '@/api/types'
import type { FireZone } from '@/map/zones'
import { formatMeasure } from '@/measures/format'

/** «Zona principal», «Zona oeste». */
export const zoneName = (zone: FireZone) =>
  zone.name === 'Principal' ? 'Zona principal' : `Zona ${zone.name.toLowerCase()}`

/** Las cifras de una zona con su horquilla, para cuando se pasa por encima de su fila: ninguna cifra va suelta. */
export function zoneRanges({ burned, fire }: FireZone): string {
  const parts = [
    burned && `Área quemada: ${formatMeasure(burned)}.`,
    fire && `Fuego activo: ${formatMeasure(fire)}.`,
    'Suman los trozos de la zona; la horquilla mueve su borde 1 px.',
  ]
  return parts.filter(Boolean).join(' ')
}

/** La medida sin su horquilla, para la fila: «≈ 8.988 ha», o «≥ 8.988 ha» si es un mínimo. La horquilla va en
 *  `zoneRanges` y en la ficha. */
export const zoneValue = (measure: Measure) =>
  `${measure.bound === 'lower' ? '' : '≈ '}${formatMeasure({ ...measure, range: null })}`
