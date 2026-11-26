/** Los núcleos bajo el humo de la imagen: los que tienen su punto dentro del humo en lon/lat. Ahí el True Color
 *  no ve el suelo, y lo que haya junto al núcleo puede no estar en el área quemada. El análisis no lo trae: se calcula en
 *  el navegador, con los contornos del humo y los núcleos cercanos. */
import type { Analysis } from '@/api/types'

import { okLayer } from './layers'

type Point = [number, number]
type Ring = Point[]

/** Un polígono del humo, con su caja: la mayoría quedan lejos de cada núcleo y se saltan. */
interface Polygon {
  rings: Ring[]
  box: [number, number, number, number]
}

/** Si el punto está dentro del anillo (regla par-impar, con el rayo hacia el este). */
function inRing([x, y]: Point, ring: Ring): boolean {
  let inside = false
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i]!
    const [xj, yj] = ring[j]!
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside
  }
  return inside
}

/** Dentro del anillo exterior y fuera de sus huecos: la regla par-impar con todos los anillos a la vez. */
function inPolygon(point: Point, { rings, box: [x0, y0, x1, y1] }: Polygon): boolean {
  const [x, y] = point
  if (x < x0 || x > x1 || y < y0 || y > y1) return false
  return rings.reduce((inside, ring) => (inRing(point, ring) ? !inside : inside), false)
}

function polygons(analysis: Analysis): Polygon[] {
  const smoke = okLayer(analysis, 'smoke')
  return (smoke?.contours?.lonlat?.features ?? []).flatMap((f) =>
    f.geometry.coordinates.map((rings) => {
      const outer = rings[0] ?? []
      const xs = outer.map((p) => p[0])
      const ys = outer.map((p) => p[1])
      return { rings, box: [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)] }
    }),
  )
}

/** Si cada núcleo cercano (`analysis.nearby.settlements`, en su orden) está bajo el humo de la imagen. Sin humo, sin
 *  humo en lon/lat o sin núcleos, ninguno. */
export function underSmoke(analysis: Analysis): boolean[] {
  const settlements = analysis.nearby?.settlements ?? []
  const smoke = settlements.length ? polygons(analysis) : []
  return settlements.map((s) => smoke.some((polygon) => inPolygon(s.lonlat, polygon)))
}
