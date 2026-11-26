import { partProgress } from './analysisLayers'
import type { MultiPolygon } from './mapStyle'
import type { Point } from './perimeter'

// El perímetro del incendio que se traza solo en la transición a la app, como un rotulador: una punta
// que avanza por el borde. Cada píxel de la línea lleva, en una textura que se pinta una vez, cuándo pasa la punta
// por él (la fracción del trazo, `drawTrace`), y el shader de `AnalysisLayers` enseña lo que ya ha quedado detrás.

/** Un anillo del perímetro, en el orden en que se traza, y la fracción del trazo (0–1) en que la punta llega a cada punto. */
export interface TraceRing {
  points: Point[]
  at: number[]
}

/** El paso más largo, en píxeles de la escena (120 m): la fracción se pinta por pasos, así que la punta avanza sin saltos. */
export const MAX_STEP = 6

/** Cada cuántos puntos del anillo principal se busca dónde empieza cada uno de los demás. */
const NEAR_STRIDE = 4

const distance = (a: Point, b: Point) => Math.hypot(a[0] - b[0], a[1] - b[1])

/** Un anillo cerrado que empieza en `start` (su índice), en sentido horario en pantalla (y hacia abajo). */
function reorder(ring: Point[], start: number): Point[] {
  const open = ring.slice(0, -1)
  const area = open.reduce((sum, [x, y], i) => {
    const [nx, ny] = open[(i + 1) % open.length]!
    return sum + x * ny - nx * y
  }, 0)
  const rotated = [...open.slice(start), ...open.slice(0, start)]
  const clockwise = area >= 0 ? rotated : [rotated[0]!, ...rotated.slice(1).reverse()]
  return [...clockwise, clockwise[0]!]
}

/** Un anillo partido en pasos de como mucho `MAX_STEP`, con el camino recorrido hasta cada punto. */
function subdivide(ring: Point[]): { points: Point[]; walked: number[] } {
  const points: Point[] = [ring[0]!]
  const walked = [0]
  for (let i = 1; i < ring.length; i++) {
    const [a, b] = [ring[i - 1]!, ring[i]!]
    const d = distance(a, b)
    const steps = Math.max(1, Math.ceil(d / MAX_STEP))
    for (let k = 1; k <= steps; k++) {
      points.push(k === steps ? b : [a[0] + ((b[0] - a[0]) * k) / steps, a[1] + ((b[1] - a[1]) * k) / steps])
      walked.push(walked.at(-1)! + d / steps)
    }
  }
  return { points, walked }
}

/**
 * Cómo se traza el perímetro del incendio (sus anillos, como MultiPolygon). Lo marca el anillo más largo, el borde
 * del incendio: va de 0 a 1, a velocidad constante, desde su punto más al sur, el más cercano a la cámara de la vista
 * 3D de la app, y en sentido horario. Los demás (las islas sin quemar y los trozos aparte) se trazan a la misma
 * velocidad, desde que la punta pasa por su punto más cercano, o antes si no les daría tiempo a acabar. Devuelve
 * también el largo del más largo, en píxeles de la escena.
 */
export function traceRings(perimeter: MultiPolygon): { rings: TraceRing[]; mainLength: number } {
  const all = perimeter.flat().filter((ring) => ring.length >= 4)
  if (all.length === 0) return { rings: [], mainLength: 0 }
  const lengths = all.map((ring) => ring.slice(1).reduce((sum, p, i) => sum + distance(ring[i]!, p), 0))
  const longest = lengths.indexOf(Math.max(...lengths))
  const southernmost = (ring: Point[]) => ring.reduce((best, [, y], i) => (y > ring[best]![1] ? i : best), 0)
  const mainRing = all[longest]!
  const main = subdivide(reorder(mainRing, southernmost(mainRing)))
  const mainLength = main.walked.at(-1)!
  const rings: TraceRing[] = [{ points: main.points, at: main.walked.map((w) => w / mainLength) }]
  // el principal en dos listas planas, uno de cada `NEAR_STRIDE` puntos: la búsqueda de abajo hace millones de
  // comparaciones al cargar, y así va cuatro veces más rápida y se equivoca en menos de 24 px (un 0,1 % del trazo)
  const near = main.points.filter((_, i) => i % NEAR_STRIDE === 0)
  const mx = Float64Array.from(near, (p) => p[0])
  const my = Float64Array.from(near, (p) => p[1])
  all.forEach((ring, index) => {
    if (index === longest) return
    // el par de puntos más cercano entre este anillo y el principal: aquí empieza, cuando la punta pasa por allí
    let best = { d: Infinity, own: 0, main: 0 }
    for (let own = 0; own < ring.length - 1; own++) {
      const [x, y] = ring[own]!
      for (let m = 0; m < mx.length; m++) {
        const d = (mx[m]! - x) ** 2 + (my[m]! - y) ** 2
        if (d < best.d) best = { d, own, main: m * NEAR_STRIDE }
      }
    }
    const { points, walked } = subdivide(reorder(ring, best.own))
    const span = walked.at(-1)! / mainLength
    const start = Math.max(0, Math.min(rings[0]!.at[best.main]!, 1 - span))
    rings.push({ points, at: walked.map((w) => start + w / mainLength) })
  })
  return { rings, mainLength }
}

/** Cuánto se ha trazado del perímetro del incendio (0–1) cuando el valor de escena `analysis` vale `value`. */
export function traceProgress(value: number): number {
  return partProgress(value, 'fire_perimeter')
}

/** Cómo lee el shader la fracción de los canales rojo y verde (0–1): 16 bits, el rojo los altos. */
export const TRACE_DECODE: readonly [number, number] = [65280 / 65535, 255 / 65535]

/** La fracción del trazo en el rojo y el verde de un píxel (0–255), que el shader lee con `TRACE_DECODE`. */
export function encodeTrace(fraction: number): [number, number] {
  const value = Math.round(Math.min(Math.max(fraction, 0), 1) * 65535)
  return [value >> 8, value & 255]
}

/**
 * Pinta en un lienzo que cubre la escena a `scale` cuándo pasa la punta por cada píxel de la línea (`encodeTrace`),
 * con un trazo de `width` píxeles de la escena: más ancho que la línea con su halo, para que el suavizado de sus
 * bordes, que mezcla la fracción con el vacío, quede fuera de lo que se ve. Cada paso, con la fracción de su mitad, y
 * del último al primero: donde dos se pisan queda el que se traza antes.
 */
export function drawTrace(ctx: CanvasRenderingContext2D, rings: TraceRing[], width: number, scale: number) {
  const steps = rings.flatMap(({ points, at }) =>
    points.slice(1).map((b, i) => ({ a: points[i]!, b, at: (at[i]! + at[i + 1]!) / 2 })),
  )
  steps.sort((p, q) => q.at - p.at)
  ctx.save()
  ctx.scale(scale, scale)
  ctx.lineCap = 'round'
  ctx.lineWidth = width
  for (const { a, b, at } of steps) {
    const [r, g] = encodeTrace(at)
    ctx.strokeStyle = `rgb(${r} ${g} 0)`
    ctx.beginPath()
    ctx.moveTo(...a)
    ctx.lineTo(...b)
    ctx.stroke()
  }
  ctx.restore()
}
