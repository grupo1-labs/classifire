import { describe, expect, it } from 'vitest'

import { activeFront } from './activeFront'
import type { LonLat } from './mercator'

/** Metros a grados alrededor de (−4°, 40°): x al este y y al norte. */
const LAT0 = 40
const at = (x: number, y: number): LonLat => [-4 + x / (111_320 * Math.cos((LAT0 * Math.PI) / 180)), LAT0 + y / 111_320]
/** Un rectángulo de `x0, y0` a `x1, y1` m, como un polígono de un anillo. */
const box = (x0: number, y0: number, x1: number, y1: number): LonLat[][] => [
  [at(x0, y0), at(x1, y0), at(x1, y1), at(x0, y1), at(x0, y0)],
]
/** De grados a metros, para mirar dónde cae el frente. */
const meters = ([lon, lat]: LonLat) => [
  (lon + 4) * 111_320 * Math.cos((LAT0 * Math.PI) / 180),
  (lat - LAT0) * 111_320,
]

describe('el frente activo en el navegador (como la maqueta del cliente final)', () => {
  it('es el borde del fuego activo a 80 m o menos de lo que no ha ardido', () => {
    // Lo quemado, un cuadrado de 1 km; el fuego activo, pegado a su borde este, de 300 a 700 m de alto y 200 m de
    // ancho: su lado este (400 m) y lo de sus lados norte y sur a menos de 80 m del este.
    const front = activeFront([box(800, 300, 1000, 700)], [box(0, 0, 1000, 1000)])
    expect(front.km).toBeGreaterThan(0.5)
    expect(front.km).toBeLessThan(0.65)
    for (const line of front.lines) for (const point of line) expect(meters(point)[0]).toBeGreaterThan(890)
  })

  it('un fuego rodeado de lo quemado no tiene frente', () => {
    const front = activeFront([box(400, 400, 600, 600)], [box(0, 0, 1000, 1000)])
    expect(front).toEqual({ lines: [], km: 0 })
  })

  it('un fuego sin nada quemado alrededor es frente entero, en una línea cerrada', () => {
    const front = activeFront([box(0, 0, 500, 500)], [])
    expect(front.km).toBeCloseTo(2, 1)
    expect(front.lines).toHaveLength(1)
    const line = front.lines[0]!
    expect(line[0]).toEqual(line[line.length - 1])
  })

  it('el lado que comparten dos niveles del fuego activo queda dentro: no es frente', () => {
    // Dos mitades que se tocan en x = 250 m: el frente es el borde de las dos juntas, 2 km, sin los 500 m del medio.
    const front = activeFront([box(0, 0, 250, 500), box(250, 0, 500, 500)], [])
    expect(front.km).toBeCloseTo(2, 1)
  })

  it('sin los tramos de menos de 120 m', () => {
    // Un rombo con la punta hacia el este de lo quemado: a 75 m, solo unas decenas de metros de borde quedan cerca de
    // lo que no ha ardido; a 10 m, más de 120.
    const diamond = (tip: number) => [[at(tip, 500), at(tip - 290, 790), at(tip - 580, 500), at(tip - 290, 210), at(tip, 500)]]
    expect(activeFront([diamond(925)], [box(0, 0, 1000, 1000)]).km).toBe(0)
    expect(activeFront([diamond(990)], [box(0, 0, 1000, 1000)]).km).toBeGreaterThan(0.12)
  })

  it('sin fuego activo, sin frente', () => {
    expect(activeFront([], [box(0, 0, 1000, 1000)])).toEqual({ lines: [], km: 0 })
  })
})
