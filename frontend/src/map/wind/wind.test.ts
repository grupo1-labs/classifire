import { describe, expect, it } from 'vitest'

import { ALOFT, bilinear, GROUND, particleCount, type WindGrid, windAt } from './wind'

/** Una malla de 3 × 2 nodos cada 0,2°, de oeste a este y de sur a norte, como `viento.json`: u, de 0 a 50 km/h. */
const grid: WindGrid = {
  lons: [-4.6, -4.4, -4.2],
  lats: [40.2, 40.4],
  paso: 0.2,
  suelo: { u: [0, 10, 20, 30, 40, 50], v: [-5, -5, -5, -5, -5, -5] },
  alto: { u: [0, 0, 0, 0, 0, 0], v: [0, 0, 0, 0, 0, 0] },
}

describe('el viento en un punto de la malla', () => {
  it('en un nodo, el del nodo', () => {
    const out = [0, 0]
    expect(bilinear(grid, grid.suelo, -4.4, 40.4, out)).toBe(true)
    expect(out[0]).toBeCloseTo(40)
    expect(out[1]).toBeCloseTo(-5)
  })

  it('entre nodos, la mezcla de los cuatro de alrededor según la distancia', () => {
    const out = [0, 0]
    bilinear(grid, grid.suelo, -4.5, 40.3, out)
    expect(out[0]).toBeCloseTo(20) // (0 + 10 + 30 + 40) / 4
    bilinear(grid, grid.suelo, -4.3, 40.25, out)
    expect(out[0]).toBeCloseTo(22.5) // 15 al sur y 45 al norte, a un cuarto del camino
  })

  it('fuera de la malla, nada', () => {
    const out = [7, 7]
    expect(bilinear(grid, grid.suelo, -4.7, 40.3, out)).toBe(false)
    expect(bilinear(grid, grid.suelo, -4.3, 40.5, out)).toBe(false)
    expect(bilinear(grid, grid.suelo, NaN, NaN, out)).toBe(false)
    expect(out).toEqual([7, 7])
  })
})

describe('el viento para el cursor y la Situación', () => {
  /** Uniforme: a 10 m sopla hacia el noreste, y a ~1.500 m, hacia el oeste. */
  const uniform: WindGrid = {
    ...grid,
    suelo: { u: Array(6).fill(10), v: Array(6).fill(10) },
    alto: { u: Array(6).fill(-20), v: Array(6).fill(0) },
  }

  it('da la velocidad y de dónde viene, que es lo contrario de hacia dónde sopla', () => {
    const ground = windAt(uniform, -4.5, 40.3)
    expect(ground?.speed).toBeCloseTo(14.14, 2)
    expect(ground?.fromDeg).toBeCloseTo(225)
    expect(ground?.from).toBe('SO')
  })

  it('a ~1.500 m, el de 850 hPa', () => {
    expect(windAt(uniform, -4.5, 40.3, 'aloft')).toMatchObject({ speed: 20, fromDeg: 90, from: 'E' })
  })

  it('del norte, a 0°', () => {
    expect(windAt(grid, -4.6, 40.2)).toMatchObject({ speed: 5, fromDeg: 0, from: 'N' })
  })

  it('fuera de la malla, nada', () => {
    expect(windAt(uniform, -3, 40.3)).toBeNull()
  })
})

describe('cómo se ve cada capa', () => {
  it('a 10 m, de cian a blanco con la velocidad: blanco desde 35 km/h', () => {
    expect(GROUND.color(0)).toEqual([110, 200, 255])
    expect(GROUND.color(14)).toEqual([168, 222, 255]) // el 40 % del camino
    expect(GROUND.color(35)).toEqual([255, 255, 255])
    expect(GROUND.color(80)).toEqual([255, 255, 255])
  })

  it('a ~1.500 m, de violeta a lavanda entre 20 y 60 km/h', () => {
    expect(ALOFT.color(10)).toEqual([175, 140, 255])
    expect(ALOFT.color(40)).toEqual([197.5, 170, 255])
    expect(ALOFT.color(90)).toEqual([220, 200, 255])
  })

  it('más opacas cuanto más viento, hasta un tope', () => {
    expect(GROUND.opacity(0)).toBeCloseTo(0.5)
    expect(GROUND.opacity(6)).toBeCloseTo(0.7)
    expect(GROUND.opacity(40)).toBeCloseTo(0.7)
    expect(ALOFT.opacity(0)).toBeCloseTo(0.4)
    expect(ALOFT.opacity(60)).toBeCloseTo(0.9)
  })

  it('la mitad de partículas que la maqueta: ~800 y ~480 a 1080p, 1.250 y 750 en una pantalla de 2560 × 1340, 150 en un móvil', () => {
    expect(particleCount(GROUND, 1920, 1080)).toBe(798)
    expect(particleCount(ALOFT, 1920, 1080)).toBe(479)
    expect(particleCount(GROUND, 2560, 1340)).toBe(1250)
    expect(particleCount(ALOFT, 2560, 1340)).toBe(750)
    expect(particleCount(GROUND, 390, 844)).toBe(150) // como poco
    expect(particleCount(ALOFT, 390, 844)).toBe(150)
  })
})
