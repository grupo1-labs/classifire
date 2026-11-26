/** El frente activo como línea (glosario: `active_front`), calculado en el navegador como `frente_activo()` de la maqueta
 *  del cliente final: el análisis aún no lo da. Es el borde del fuego activo a `FRONT_M` o menos de
 *  lo que no ha ardido (ni área quemada, probable o posible, ni fuego activo). El fuego activo suele llevar un halo de
 *  área quemada de uno o dos píxeles, así que «el borde que no toca lo quemado» saldría casi vacío: la distancia lo
 *  salva. Sin los tramos de menos de `MIN_RUN_M`.
 *
 *  Cómo: lo quemado y el fuego, en una malla de `CELL_M` alrededor del fuego; la distancia de cada celda a la más cercana
 *  sin arder (chaflán 3-4, a ±8 % de la euclídea); y el borde de la unión del fuego, cada `CELL_M` como mucho, partido
 *  en tramos por esa distancia y simplificado (Douglas-Peucker, `SIMPLIFY_M`). */
import type { Analysis, Level } from '@/api/types'

import { okLayer } from './mapControls'
import type { LonLat } from './mercator'

/** Hasta dónde un borde del fuego «da» a lo que no ha ardido, en m: el de la maqueta. */
export const FRONT_M = 80
/** Los tramos más cortos no cuentan, en m: los de la maqueta. */
const MIN_RUN_M = 120
/** Cada tramo se simplifica con esta tolerancia, en m, antes de medirlo: el borde sale en escalera, con los píxeles de
 *  la imagen, y la escalera mide hasta un 41 % más que la línea. La de la maqueta. */
const SIMPLIFY_M = 8
/** El lado de una celda de la malla, en m. */
const CELL_M = 20
const M_PER_DEGREE = 111_320

export interface ActiveFront {
  /** Los tramos, en lon/lat; uno que da la vuelta entera va cerrado (su último punto es el primero). */
  lines: LonLat[][]
  /** Lo que miden, en km. */
  km: number
}

/** Un polígono: su anillo exterior y sus huecos. */
type Polygon = LonLat[][]

const NO_FRONT: ActiveFront = { lines: [], km: 0 }

/** La malla: de lon/lat a celdas (x al este, y al sur desde el noroeste de la caja) y su tamaño. */
interface Grid {
  toCell(p: LonLat): [number, number]
  width: number
  height: number
  /** Metros por grado de longitud a su latitud. */
  mLon: number
}

function gridAround(fire: Polygon[], margin: number): Grid | null {
  let [west, south, east, north] = [Infinity, Infinity, -Infinity, -Infinity]
  for (const polygon of fire)
    for (const [lon, lat] of polygon[0] ?? []) {
      west = Math.min(west, lon)
      east = Math.max(east, lon)
      south = Math.min(south, lat)
      north = Math.max(north, lat)
    }
  if (!Number.isFinite(west)) return null
  const mLon = M_PER_DEGREE * Math.cos((((south + north) / 2) * Math.PI) / 180)
  const toCell = ([lon, lat]: LonLat): [number, number] => [
    ((lon - west) * mLon) / CELL_M + margin,
    ((north - lat) * M_PER_DEGREE) / CELL_M + margin,
  ]
  const [w, h] = toCell([east, south])
  return { toCell, width: Math.ceil(w) + margin, height: Math.ceil(h) + margin, mLon }
}

/** Marca en `mask` las celdas cuyo centro cae dentro del polígono (par-impar con todos sus anillos), fila a fila. */
function fill(mask: Uint8Array, grid: Grid, polygon: Polygon) {
  const rings = polygon.map((ring) => ring.map(grid.toCell))
  let [top, bottom] = [Infinity, -Infinity]
  for (const [, y] of rings[0] ?? []) {
    top = Math.min(top, y)
    bottom = Math.max(bottom, y)
  }
  const first = Math.max(0, Math.floor(top - 0.5))
  const last = Math.min(grid.height - 1, Math.ceil(bottom - 0.5))
  if (first > last) return
  // Los cortes de cada fila con los lados del polígono, recorriendo cada lado una vez.
  const cuts: number[][] = Array.from({ length: last - first + 1 }, () => [])
  for (const ring of rings)
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [x1, y1] = ring[j]!
      const [x2, y2] = ring[i]!
      if (y1 === y2) continue
      const from = Math.max(first, Math.ceil(Math.min(y1, y2) - 0.5))
      const to = Math.min(last, Math.ceil(Math.max(y1, y2) - 0.5) - 1)
      for (let row = from; row <= to; row++) {
        const y = row + 0.5
        cuts[row - first]!.push(x1 + ((y - y1) * (x2 - x1)) / (y2 - y1))
      }
    }
  cuts.forEach((xs, k) => {
    xs.sort((a, b) => a - b)
    const offset = (first + k) * grid.width
    for (let n = 0; n + 1 < xs.length; n += 2) {
      const from = Math.max(0, Math.ceil(xs[n]! - 0.5))
      const to = Math.min(grid.width - 1, Math.floor(xs[n + 1]! - 0.5))
      for (let x = from; x <= to; x++) mask[offset + x] = 1
    }
  })
}

/** La distancia de cada celda a la más cercana sin arder, en tercios de celda (chaflán 3-4, en dos pasadas). */
function distanceToUnburned(mask: Uint8Array, width: number, height: number): Uint16Array {
  const FAR = 65_000
  const d = new Uint16Array(mask.length)
  for (let i = 0; i < mask.length; i++) d[i] = mask[i] ? FAR : 0
  const relax = (i: number, j: number, w: number) => {
    const via = d[j]! + w
    if (via < d[i]!) d[i] = via
  }
  for (let y = 0; y < height; y++)
    for (let x = 0; x < width; x++) {
      const i = y * width + x
      if (!d[i]) continue
      if (x > 0) relax(i, i - 1, 3)
      if (y > 0) {
        relax(i, i - width, 3)
        if (x > 0) relax(i, i - width - 1, 4)
        if (x < width - 1) relax(i, i - width + 1, 4)
      }
    }
  for (let y = height - 1; y >= 0; y--)
    for (let x = width - 1; x >= 0; x--) {
      const i = y * width + x
      if (!d[i]) continue
      if (x < width - 1) relax(i, i + 1, 3)
      if (y < height - 1) {
        relax(i, i + width, 3)
        if (x < width - 1) relax(i, i + width + 1, 4)
        if (x > 0) relax(i, i + width - 1, 4)
      }
    }
  return d
}

const key = ([lon, lat]: LonLat) => `${lon},${lat}`

/** Los lados del borde de la unión de los polígonos: los que salen una sola vez. Los niveles del fuego activo se tocan
 *  (el bajo suele rodear al alto) con los mismos vértices, y el lado que comparten queda dentro del fuego. */
function outerEdges(polygons: Polygon[]): [LonLat, LonLat][] {
  const edges: [LonLat, LonLat][] = []
  const count = new Map<string, number>()
  const edgeKey = (a: LonLat, b: LonLat) => {
    const [ka, kb] = [key(a), key(b)]
    return ka < kb ? `${ka}|${kb}` : `${kb}|${ka}`
  }
  for (const polygon of polygons)
    for (const ring of polygon)
      for (let i = 0; i + 1 < ring.length; i++) {
        const [a, b] = [ring[i]!, ring[i + 1]!]
        if (a[0] === b[0] && a[1] === b[1]) continue
        const k = edgeKey(a, b)
        count.set(k, (count.get(k) ?? 0) + 1)
        edges.push([a, b])
      }
  return edges.filter(([a, b]) => count.get(edgeKey(a, b)) === 1)
}

/** Los tramos que forman unos segmentos, unidos por sus puntos comunes: un tramo sigue mientras su punto tiene dos
 *  segmentos; uno que da la vuelta entera acaba en su primer punto. */
function chain(segments: [LonLat, LonLat][]): LonLat[][] {
  const at = new Map<string, number[]>()
  segments.forEach(([p, q], i) => {
    for (const k of [key(p), key(q)]) {
      const list = at.get(k)
      if (list) list.push(i)
      else at.set(k, [i])
    }
  })
  const used = new Uint8Array(segments.length)
  /** Sigue desde `point`, por donde no es el segmento `from`, hasta un punto sin dos segmentos o ya recorrido. */
  const extend = (point: LonLat, from: number): LonLat[] => {
    const out: LonLat[] = []
    let last = from
    for (;;) {
      const next = at.get(key(point))!
      if (next.length !== 2) return out
      const s = next[0] === last ? next[1]! : next[0]!
      if (used[s]) return out
      used[s] = 1
      const [p, q] = segments[s]!
      point = key(p) === key(point) ? q : p
      out.push(point)
      last = s
    }
  }
  const lines: LonLat[][] = []
  segments.forEach(([p, q], i) => {
    if (used[i]) return
    used[i] = 1
    const forward = extend(q, i)
    const backward = extend(p, i)
    lines.push([...backward.reverse(), p, q, ...forward])
  })
  return lines
}

/** La línea simplificada con Douglas-Peucker: sin los puntos a menos de `tolerance` m de la recta de sus vecinos. */
function simplify(line: LonLat[], mLon: number, tolerance = SIMPLIFY_M): LonLat[] {
  if (line.length < 3) return line
  const xy = line.map(([lon, lat]) => [lon * mLon, lat * M_PER_DEGREE] as const)
  const keep = new Uint8Array(line.length)
  keep[0] = keep[line.length - 1] = 1
  const stack: [number, number][] = [[0, line.length - 1]]
  while (stack.length) {
    const [a, b] = stack.pop()!
    const [ax, ay] = xy[a]!
    const [bx, by] = xy[b]!
    const [dx, dy] = [bx - ax, by - ay]
    const span = Math.hypot(dx, dy)
    let [far, worst] = [-1, tolerance]
    for (let i = a + 1; i < b; i++) {
      const [px, py] = xy[i]!
      const off = span ? Math.abs(dx * (ay - py) - dy * (ax - px)) / span : Math.hypot(px - ax, py - ay)
      if (off > worst) [far, worst] = [i, off]
    }
    if (far < 0) continue
    keep[far] = 1
    stack.push([a, far], [far, b])
  }
  return line.filter((_, i) => keep[i])
}

/** El frente activo de unos polígonos del fuego activo (`fire`) y de lo quemado (`burned`), en lon/lat. */
export function activeFront(fire: Polygon[], burned: Polygon[], meters = FRONT_M): ActiveFront {
  const reach = Math.ceil(meters / CELL_M)
  const grid = gridAround(fire, reach + 2)
  if (!grid) return NO_FRONT
  const mask = new Uint8Array(grid.width * grid.height)
  for (const polygon of [...burned, ...fire]) fill(mask, grid, polygon)
  const distance = distanceToUnburned(mask, grid.width, grid.height)
  const limit = (3 * meters) / CELL_M
  const near = ([lon, lat]: LonLat) => {
    const [x, y] = grid.toCell([lon, lat])
    const cx = Math.min(grid.width - 1, Math.max(0, Math.floor(x)))
    const cy = Math.min(grid.height - 1, Math.max(0, Math.floor(y)))
    return distance[cy * grid.width + cx]! <= limit
  }
  const length = (line: LonLat[]) =>
    line.reduce(
      (sum, p, i) =>
        i ? sum + Math.hypot((p[0] - line[i - 1]![0]) * grid.mLon, (p[1] - line[i - 1]![1]) * M_PER_DEGREE) : 0,
      0,
    )

  const lines: LonLat[][] = []
  let total = 0
  const keep = (run: LonLat[]) => {
    const line = simplify(run, grid.mLon)
    const m = length(line)
    if (m < MIN_RUN_M) return
    lines.push(line)
    total += m
  }
  // Los lados del borde del fuego, partidos cada `CELL_M` como mucho: los trozos con sus dos puntos cerca de lo que no
  // ha ardido son el frente.
  const segments: [LonLat, LonLat][] = []
  for (const [a, b] of outerEdges(fire)) {
    const steps = Math.max(1, Math.ceil(Math.hypot((b[0] - a[0]) * grid.mLon, (b[1] - a[1]) * M_PER_DEGREE) / CELL_M))
    const points: LonLat[] = Array.from({ length: steps + 1 }, (_, k) =>
      k === 0 ? a : k === steps ? b : [a[0] + ((b[0] - a[0]) * k) / steps, a[1] + ((b[1] - a[1]) * k) / steps],
    )
    const front = points.map(near)
    for (let k = 0; k < steps; k++) if (front[k] && front[k + 1]) segments.push([points[k]!, points[k + 1]!])
  }
  for (const run of chain(segments)) keep(run)
  return lines.length ? { lines, km: total / 1000 } : NO_FRONT
}

/** El frente activo de un análisis: todo su fuego activo y su área quemada probable y posible, en lon/lat. */
export function analysisFront(analysis: Analysis): ActiveFront {
  const polygons = (kind: 'active_fire' | 'burned_area', levels?: Level[]) =>
    (okLayer(analysis, kind)?.contours?.lonlat?.features ?? [])
      .filter((f) => !levels || levels.includes(f.properties.level))
      .flatMap((f) => f.geometry.coordinates as LonLat[][][])
  return activeFront(polygons('active_fire'), polygons('burned_area', ['high', 'nominal']))
}
