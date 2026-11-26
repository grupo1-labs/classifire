import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { DEFAULT_BLEND, type Slide } from '../deck/deck'
import { sceneValue } from '../deck/sceneValue'
import { slides } from '../slides'
import type { Analysis } from './analysisLayers'
import type { MultiPolygon } from './mapStyle'
import { burnedAreaLines } from './perimeter'
import { MAX_STEP, TRACE_DECODE, encodeTrace, traceProgress, traceRings } from './trace'

// El perímetro del incendio que se traza solo en la transición, con el del análisis del par oficial.

const analysis = JSON.parse(readFileSync(new URL('../../public/analisis-26jul.json', import.meta.url), 'utf8')) as Analysis
const { perimeter } = burnedAreaLines(analysis.layers.find((l) => l.kind === 'burned_area')!)

const length = (points: [number, number][]) =>
  points.slice(1).reduce((sum, [x, y], i) => sum + Math.hypot(x - points[i]![0], y - points[i]![1]), 0)

/** El área con signo de un anillo en píxeles (y hacia abajo): positiva si va en sentido horario en pantalla. */
const screenArea = (points: [number, number][]) =>
  points.slice(1).reduce((sum, [x, y], i) => sum + points[i]![0] * y - x * points[i]![1], 0) / 2

describe('traceRings', () => {
  const { rings, mainLength } = traceRings(perimeter)

  it('traza todos los anillos del perímetro del incendio, sin dejarse ninguno', () => {
    expect(rings).toHaveLength(perimeter.flat().length)
    expect(rings.reduce((sum, r) => sum + length(r.points), 0)).toBeCloseTo(
      perimeter.flat().reduce((sum, r) => sum + length(r), 0),
      0,
    )
  })

  it('el más largo va de 0 a 1 a velocidad constante, en sentido horario en pantalla y desde su punto más al sur', () => {
    const main = rings[0]!
    expect(length(main.points)).toBeCloseTo(mainLength, 6)
    expect(mainLength).toBeCloseTo(Math.max(...perimeter.flat().map(length)), 6)
    expect(main.at[0]).toBe(0)
    expect(main.at.at(-1)).toBeCloseTo(1, 9)
    // cerrado, y la fracción de cada punto es la del camino recorrido
    expect(main.points[0]).toEqual(main.points.at(-1))
    for (const i of [10, 500, 3000]) expect(main.at[i]).toBeCloseTo(length(main.points.slice(0, i + 1)) / mainLength, 9)
    expect(screenArea(main.points)).toBeGreaterThan(0)
    expect(main.points[0]![1]).toBe(Math.max(...main.points.map(([, y]) => y)))
  })

  it('en pasos de como mucho MAX_STEP píxeles, para que la punta avance sin saltos', () => {
    for (const { points, at } of rings) {
      for (let i = 1; i < points.length; i++) {
        expect(Math.hypot(points[i]![0] - points[i - 1]![0], points[i]![1] - points[i - 1]![1])).toBeLessThanOrEqual(MAX_STEP + 1e-9)
        expect(at[i]).toBeGreaterThanOrEqual(at[i - 1]!)
      }
    }
  })

  it('los demás, a la misma velocidad, desde donde la punta pasa más cerca, y acaban a tiempo', () => {
    const main = rings[0]!
    for (const { points, at } of rings.slice(1)) {
      expect(at.at(-1)! - at[0]!).toBeCloseTo(length(points) / mainLength, 9)
      expect(at[0]).toBeGreaterThanOrEqual(0)
      expect(at.at(-1)).toBeLessThanOrEqual(1 + 1e-9)
      // empieza cuando la punta pasa por el punto del anillo principal más cercano (si le da tiempo a acabar)
      const [sx, sy] = points[0]!
      const nearest = main.points.reduce((best, p, i) =>
        Math.hypot(p[0] - sx, p[1] - sy) < Math.hypot(main.points[best]![0] - sx, main.points[best]![1] - sy) ? i : best, 0)
      expect(at[0]).toBeCloseTo(Math.min(main.at[nearest]!, 1 - (at.at(-1)! - at[0]!)), 2)
    }
  })

  it('sin perímetro, no traza nada', () => {
    expect(traceRings([])).toEqual({ rings: [], mainLength: 0 })
    const square: MultiPolygon = [[[[0, 0], [0, 4], [4, 4], [4, 0], [0, 0]]]]
    expect(traceRings(square).rings[0]!.points[0]).toEqual([0, 4])
  })
})

describe('encodeTrace', () => {
  it('guarda la fracción en dos canales de 8 bits, que el shader lee con TRACE_DECODE', () => {
    for (const f of [0, 1e-4, 0.25, 0.5, 0.731, 0.99999, 1]) {
      const [r, g] = encodeTrace(f)
      expect(Number.isInteger(r) && Number.isInteger(g) && r >= 0 && r <= 255 && g >= 0 && g <= 255).toBe(true)
      expect(Math.abs((r / 255) * TRACE_DECODE[0] + (g / 255) * TRACE_DECODE[1] - f)).toBeLessThan(1e-5)
    }
  })
})

describe('traceProgress', () => {
  const s = slides.find((slide) => slide.id === 'transicion') as Slide
  const blend = s.blend ?? DEFAULT_BLEND
  // en la transición, el valor `analysis` sube desde 0 (la clave no lo usa) durante su fundido
  const at = (seconds: number) => traceProgress(sceneValue(s, 'analysis', 0, { from: 0, elapsed: seconds }))
  const times = Array.from({ length: 401 }, (_, i) => (blend * i) / 400)

  it('empieza en 0, avanza con el valor y llega entero, en 2–3 s', () => {
    expect(at(0)).toBe(0)
    times.slice(1).forEach((t, i) => expect(at(t)).toBeGreaterThanOrEqual(at(times[i]!)))
    const start = times.find((t) => at(t) > 0)!
    const end = times.find((t) => at(t) === 1)!
    expect(end - start).toBeGreaterThanOrEqual(2)
    expect(end - start).toBeLessThanOrEqual(3)
    expect(at(blend)).toBe(1)
  })

  it('la punta va a velocidad constante', () => {
    const inside = times.filter((t) => at(t) > 0.05 && at(t) < 0.95)
    const speeds = inside.slice(1).map((t, i) => (at(t) - at(inside[i]!)) / (t - inside[i]!))
    expect(Math.max(...speeds) / Math.min(...speeds)).toBeLessThan(1.02)
  })
})
