/** Las zonas del incendio: los grupos de trozos de fuego activo y de área quemada cercanos, para ir a cada
 *  una con la cámara y orbitarla en 3D. Salen de los trozos del contrato (`measures.components`, los 50 más grandes
 *  de cada capa), con sus áreas y sus horquillas: las cifras son las del análisis. */
import type { Analysis, Measure, NearbySettlement } from '@/api/types'

import { type LonLat, type LonLatBox, pixelToLonLat } from './mercator'

/** Una zona del incendio. */
export interface FireZone {
  /** Su posición frente a la otra: «Oeste» y «Este», o «Norte» y «Sur». Si es la única, «Principal». */
  name: string
  /** El núcleo que la nombra («junto a El Tiemblo»): el más cercano a su frente activo con al menos 1.000
   *  habitantes, si está a 5 km o menos; si no, el más cercano. Null sin núcleos cercanos en ella. */
  namedAfter: string | null
  /** Su centro, el de su área quemada: el eje de la órbita. */
  center: LonLat
  /** Su caja, la de sus trozos: lo que encuadra la cámara. */
  box: LonLatBox
  /** El área quemada y el fuego activo de sus trozos: la suma de sus áreas y de sus horquillas. Si al análisis le
   *  faltan trozos que suman más del 1 % de la capa, es un mínimo (`bound: 'lower'`). Null si no tiene. */
  burned: Measure | null
  fire: Measure | null
  /** Cuántos núcleos cercanos tiene: los que tienen en ella su punto más próximo del frente activo. Null sin
   *  `nearby`. */
  nearbyCount: number | null
}

/** Los trozos a menos de esto, de caja a caja, son de la misma zona. */
const JOIN_M = 1500
/** Las zonas que se enseñan como mucho: «las dos zonas principales del fuego». */
const MAX_ZONES = 2
/** Una zona tiene, como poco, esta parte del área de la mayor: un trozo suelto no es una zona. */
const MIN_SHARE = 0.1
/** Un núcleo con estos habitantes nombra la zona antes que uno más cercano, si está a `TOWN_WITHIN_M` o menos de su
 *  frente: una urbanización de 5 vecinos no orienta, y un pueblo a 10 km no está «junto a» ella. */
const TOWN_POPULATION = 1000
const TOWN_WITHIN_M = 5000
/** Lo que pueden sumar los trozos que el análisis no trae (más allá de los 50 más grandes) sin que la cifra de una
 *  zona pase a ser un mínimo: la horquilla de mover el borde 1 px ya es mucho mayor. */
const MISSING_SHARE = 0.01
const M_PER_DEGREE = 111_320

type Kind = 'burned_area' | 'active_fire'

/** Un trozo del análisis, en lon/lat, y si al análisis le faltan otros de su capa (`partial`). */
interface Component {
  kind: Kind
  area: Measure
  center: LonLat
  box: LonLatBox
  partial: boolean
}

/** Si el análisis enseña un incendio: algo por encima del nivel bajo en el área quemada o en el fuego activo. En una
 *  imagen sin incendio, el análisis deja lo que marque en nivel bajo, poco seguro. */
export function detectsFire(analysis: Analysis): boolean {
  return analysis.layers.some(
    (l) =>
      (l.kind === 'burned_area' || l.kind === 'active_fire') &&
      l.status === 'ok' &&
      (l.contours?.pixel.features ?? []).some((f) => f.properties.level !== 'low'),
  )
}

/** Las zonas del incendio, en el orden del mapa (de oeste a este o de norte a sur). Sin georreferencia o sin incendio,
 *  ninguna: lo de nivel bajo de una imagen sin incendio no son zonas de un incendio. */
export function fireZones(analysis: Analysis): FireZone[] {
  const corners = analysis.georeference?.corners_lonlat
  if (!corners || !detectsFire(analysis)) return []
  const toLonLat = pixelToLonLat(corners, analysis.grid)
  const lat = corners.reduce((sum, [, la]) => sum + la, 0) / corners.length
  const perDegree: MetersPerDegree = [M_PER_DEGREE * Math.cos((lat * Math.PI) / 180), M_PER_DEGREE]
  const components = (['burned_area', 'active_fire'] as const).flatMap((kind) => {
    const measures = analysis.layers.find((l) => l.kind === kind && l.status === 'ok')?.measures
    if (!measures) return []
    const partial = measures.area.value - area(measures.components) > MISSING_SHARE * measures.area.value
    return measures.components.flatMap((c): Component[] => {
      if (!c.centroid_lonlat) return []
      const [x0, y0, x1, y1] = c.bbox_px
      const corners: [number, number][] = [
        [x0, y0],
        [x1, y0],
        [x1, y1],
        [x0, y1],
      ]
      return [{ kind, area: c.area, center: c.centroid_lonlat, box: boxOf(corners.map(toLonLat)), partial }]
    })
  })
  const groups = group(components, perDegree).sort((a, b) => area(b) - area(a))
  const biggest = groups[0]
  if (!biggest) return []
  const main = groups.filter((g) => area(g) >= MIN_SHARE * area(biggest)).slice(0, MAX_ZONES)

  // Cada núcleo cercano, en el grupo de su punto más próximo del frente activo: uno suelto se queda fuera de las zonas.
  const nearby = analysis.nearby?.settlements
  const owned = new Map<Component[], NearbySettlement[]>()
  for (const s of nearby ?? []) {
    const owner = closest(groups, s.front_lonlat, perDegree)
    owned.set(owner, [...(owned.get(owner) ?? []), s])
  }

  const zones = main.map((members): Omit<FireZone, 'name'> => {
    // Del más próximo al más lejano, como en el contrato.
    const mine = owned.get(members) ?? []
    const town = mine.find((s) => (s.population ?? 0) >= TOWN_POPULATION && s.distance.value <= TOWN_WITHIN_M)
    const burned = members.filter((c) => c.kind === 'burned_area')
    return {
      namedAfter: (town ?? mine[0])?.name ?? null,
      center: weightedCenter(burned.length ? burned : members),
      box: boxOf(
        members.flatMap(({ box: [w, s, e, n] }): LonLat[] => [
          [w, s],
          [e, n],
        ]),
      ),
      burned: total(burned),
      fire: total(members.filter((c) => c.kind === 'active_fire')),
      nearbyCount: nearby ? mine.length : null,
    }
  })
  return named(zones, perDegree)
}

/** Los metros de un grado en la latitud de la huella: de este a oeste y de norte a sur. */
type MetersPerDegree = [x: number, y: number]

function boxOf(points: LonLat[]): LonLatBox {
  const lons = points.map(([lon]) => lon)
  const lats = points.map(([, lat]) => lat)
  return [Math.min(...lons), Math.min(...lats), Math.max(...lons), Math.max(...lats)]
}

/** Los metros entre dos cajas, o 0 si se tocan. */
function gap(a: LonLatBox, b: LonLatBox, [mx, my]: MetersPerDegree): number {
  const dx = Math.max(0, a[0] - b[2], b[0] - a[2]) * mx
  const dy = Math.max(0, a[1] - b[3], b[1] - a[3]) * my
  return Math.hypot(dx, dy)
}

/** Los trozos agrupados: dos van juntos si sus cajas están a `JOIN_M` o menos, directamente o por una cadena de
 *  trozos. La caja es un atajo: un trozo dentro de la caja de uno grande va con él aunque esté a varios km de su
 *  borde. Con los contornos se mide lo mismo en los dos incendios de la Sierra Oeste: el 24 jul, Oeste y Este; el
 *  26 jul (Ávila-Madrid), uno solo, porque hay trozos a menos de 500 m entre las dos manchas grandes. */
function group(components: Component[], perDegree: MetersPerDegree): Component[][] {
  const parent = components.map((_, i) => i)
  const root = (i: number): number => (parent[i] === i ? i : (parent[i] = root(parent[i]!)))
  components.forEach((a, i) => {
    for (let j = i + 1; j < components.length; j++) {
      if (gap(a.box, components[j]!.box, perDegree) <= JOIN_M) parent[root(i)] = root(j)
    }
  })
  const groups = new Map<number, Component[]>()
  components.forEach((c, i) => groups.set(root(i), [...(groups.get(root(i)) ?? []), c]))
  return [...groups.values()]
}

const area = (components: { area: Measure }[]) => components.reduce((sum, c) => sum + c.area.value, 0)

/** El grupo con el trozo más cercano al punto. */
function closest(groups: Component[][], [lon, lat]: LonLat, perDegree: MetersPerDegree): Component[] {
  const point: LonLatBox = [lon, lat, lon, lat]
  const distance = (members: Component[]) => Math.min(...members.map((c) => gap(c.box, point, perDegree)))
  return groups.reduce((best, g) => (distance(g) < distance(best) ? g : best))
}

function weightedCenter(components: Component[]): LonLat {
  const weight = area(components)
  const mean = (i: 0 | 1) => components.reduce((sum, c) => sum + c.center[i] * c.area.value, 0) / weight
  return [mean(0), mean(1)]
}

/** La suma de las áreas de los trozos, con la de sus horquillas; un mínimo si a su capa le faltan trozos. */
function total(components: Component[]): Measure | null {
  const first = components[0]
  if (!first) return null
  const sum = (value: (m: Measure) => number) => components.reduce((s, c) => s + value(c.area), 0)
  return {
    value: sum((m) => m.value),
    unit: first.area.unit,
    range: [sum((m) => m.range?.[0] ?? m.value), sum((m) => m.range?.[1] ?? m.value)],
    bound: first.partial ? 'lower' : null,
  }
}

/** El nombre de cada zona por su posición frente a la otra, y en ese orden: de oeste a este si están más separadas
 *  en ese sentido; si no, de norte a sur. */
function named(zones: Omit<FireZone, 'name'>[], [mx, my]: MetersPerDegree): FireZone[] {
  const [a, b] = zones
  if (!a) return []
  if (!b) return [{ ...a, name: 'Principal' }]
  const dx = (b.center[0] - a.center[0]) * mx
  const dy = (b.center[1] - a.center[1]) * my
  if (Math.abs(dx) >= Math.abs(dy)) {
    const [west, east] = dx >= 0 ? [a, b] : [b, a]
    return [
      { ...west, name: 'Oeste' },
      { ...east, name: 'Este' },
    ]
  }
  const [north, south] = dy >= 0 ? [b, a] : [a, b]
  return [
    { ...north, name: 'Norte' },
    { ...south, name: 'Sur' },
  ]
}
