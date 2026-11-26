import { describe, expect, it } from 'vitest'
import { WIND } from './coords'
import { activeFire, fireMask, plumeField, plumeSources, smokeMask } from './smokeVolume'

describe('smokeMask', () => {
  it('ve humo en lo gris y algo claro, y no en el suelo ni en la cicatriz quemada', () => {
    expect(smokeMask(0.47, 0.45, 0.43)).toBeGreaterThan(0.9) // penacho denso
    expect(smokeMask(0.33, 0.32, 0.31)).toBeGreaterThan(0.2) // velo fino
    expect(smokeMask(0.33, 0.32, 0.31)).toBeLessThan(0.8)
    expect(smokeMask(0.5, 0.3, 0.2)).toBe(0) // suelo marrón, saturado
    expect(smokeMask(0.2, 0.18, 0.17)).toBe(0) // cicatriz oscura
  })
})

describe('fireMask', () => {
  it('ve fuego en el rojo o amarillo muy brillante del SWIR, y no en la vegetación ni en lo quemado', () => {
    expect(fireMask(0.95, 0.35, 0.3)).toBeGreaterThan(0.9) // frente rojo
    expect(fireMask(0.98, 0.8, 0.3)).toBeGreaterThan(0.5) // frente amarillo
    expect(fireMask(0.3, 0.75, 0.3)).toBe(0) // vegetación verde
    expect(fireMask(0.45, 0.2, 0.2)).toBe(0) // cicatriz quemada, granate oscuro
  })
})

describe('activeFire', () => {
  it('se queda con el fuego que tiene humo a menos de unos 2 km y quita el que no (una cicatriz vieja es roja en el SWIR, pero no echa humo)', () => {
    // celdas de 3,4 unidades (340 m), como la rejilla real; 2 km son unas 6 celdas
    const [nx, ny] = [100, 40]
    const fire = new Float32Array(nx * ny)
    const smoke = new Float32Array(nx * ny)
    fire[15 + nx * 20] = 1 // dentro de una zona con humo
    fire[85 + nx * 20] = 1 // lejos de todo humo
    for (let j = 15; j < 25; j++) for (let i = 10; i < 20; i++) smoke[i + nx * j] = 0.3
    const active = activeFire(fire, smoke, nx, ny, [3.4, 3.4])
    expect(active[15 + nx * 20]!).toBeGreaterThan(0.9)
    expect(active[85 + nx * 20]!).toBe(0)
  })
})

describe('plumeSources', () => {
  // celdas de 3,4 unidades (340 m), como la rejilla real
  const [nx, ny] = [80, 40]
  const cell = [3.4, 3.4] as const

  it('el humo sale a lo largo de todo el frente, aunque el frente del SWIR esté a trozos', () => {
    const fire = new Float32Array(nx * ny)
    for (let i = 10; i < 70; i += 3) fire[i + nx * 20] = 1 // un píxel de cada tres
    const { source } = plumeSources(fire, nx, ny, cell)
    for (let i = 12; i < 68; i++) expect(source[i + nx * 20]!).toBeGreaterThan(0.5)
  })

  it('un frente denso arde más que uno a trozos', () => {
    const dense = new Float32Array(nx * ny)
    const sparse = new Float32Array(nx * ny)
    for (let j = 18; j < 23; j++) for (let i = 10; i < 70; i++) dense[i + nx * j] = 1
    for (let i = 10; i < 70; i += 4) sparse[i + nx * 20] = 1
    const strong = plumeSources(dense, nx, ny, cell).intensity[40 + nx * 20]!
    const weak = plumeSources(sparse, nx, ny, cell).intensity[40 + nx * 20]!
    expect(strong).toBeGreaterThan(0.9)
    expect(weak).toBeLessThan(0.6)
    expect(weak).toBeGreaterThan(0.1)
  })
})

describe('plumeField', () => {
  const nx = 80
  const ny = 60
  const cell = [1, 1] as const
  // el fuego, viento arriba del centro: lo que va 40 celdas viento abajo cabe en la rejilla con cualquier viento
  const fire = [Math.round(nx / 2 - WIND.x * 20), Math.round(ny / 2 - WIND.y * 20)] as const
  const source = new Float32Array(nx * ny)
  const intensity = new Float32Array(nx * ny)
  source[fire[0] + nx * fire[1]] = 1
  intensity[fire[0] + nx * fire[1]] = 0.7
  const field = plumeField(source, intensity, nx, ny, cell, 30)
  const at = (grid: Float32Array, x: number, y: number) => grid[Math.round(x) + nx * Math.round(y)]!
  const down = (d: number) => [fire[0] + WIND.x * d, fire[1] + WIND.y * d] as const

  it('lleva el humo a favor del viento (WIND) y se apaga con la distancia', () => {
    expect(at(field.strength, ...down(10))).toBeGreaterThan(at(field.strength, ...down(40)))
    expect(at(field.strength, ...down(40))).toBeGreaterThan(0)
  })

  it('no llega viento arriba', () => {
    expect(at(field.strength, ...down(-6))).toBe(0)
  })

  it('sabe a qué distancia viento abajo está del fuego', () => {
    expect(at(field.distance, ...down(20))).toBeGreaterThan(16)
    expect(at(field.distance, ...down(20))).toBeLessThan(24)
    expect(at(field.distance, ...down(40))).toBeGreaterThan(at(field.distance, ...down(20)))
  })

  it('lleva la intensidad del fuego sin apagarla: decide cuánto sube el penacho', () => {
    expect(at(field.intensity, ...down(40))).toBeCloseTo(0.7, 1)
  })

  it('se ensancha al alejarse como un cono, sin diluirse', () => {
    const across = { x: -WIND.y, y: WIND.x }
    const side = (d: number, off: number) => at(field.strength, down(d)[0] + across.x * off, down(d)[1] + across.y * off)
    expect(side(8, 10)).toBeLessThan(1e-3)
    expect(side(40, 10)).toBeGreaterThan(0.02)
  })

  it('suavizado, un frente a trozos da un penacho continuo y no filamentos (que al subir harían un peine)', () => {
    // fuentes sueltas cada 4 celdas en una línea perpendicular al viento
    const comb = new Float32Array(nx * ny)
    const ones = new Float32Array(nx * ny).fill(1)
    const across = { x: -WIND.y, y: WIND.x }
    for (let k = -20; k <= 20; k += 4) comb[Math.round(40 + across.x * k) + nx * Math.round(20 + across.y * k)] = 1
    const sharp = plumeField(comb, ones, nx, ny, cell, 30)
    const smooth = plumeField(comb, ones, nx, ny, cell, 30, 2)
    /** Cuánto sube y baja la fuerza a lo ancho, a 6 celdas viento abajo. */
    const ripple = (f: typeof sharp) => {
      const row: number[] = []
      for (let k = -12; k <= 12; k++) row.push(at(f.strength, 40 + WIND.x * 6 + across.x * k, 20 + WIND.y * 6 + across.y * k))
      return Math.max(...row) - Math.min(...row)
    }
    expect(ripple(smooth)).toBeLessThan(0.5 * ripple(sharp))
  })
})
