import { describe, expect, it } from 'vitest'

import { type ParticleFrame, Particles, STATE, STATE_FLOATS } from './particles'
import { lonOf, mercX, mercY } from './projection'
import { GROUND, type WindGrid } from './wind'

/** Una malla de 1° × 1° (6 × 6 nodos cada 0,2°) con el mismo viento en todas partes, en km/h hacia el este y el norte. */
function uniformWind(u: number, v: number): WindGrid {
  const nodes = (start: number) => Array.from({ length: 6 }, (_, i) => start + i * 0.2)
  const fill = (value: number) => Array<number>(36).fill(value)
  return { lons: nodes(-5), lats: nodes(40), paso: 0.2, suelo: { u: fill(u), v: fill(v) }, alto: { u: fill(0), v: fill(0) } }
}

/** Lo que se ve: una caja en lon/lat como toda la pantalla, de arriba abajo (la matriz de Mercator a clip). */
function view(west: number, south: number, east: number, north: number): number[] {
  const [x0, x1, y0, y1] = [mercX(west), mercX(east), mercY(north), mercY(south)]
  return [2 / (x1 - x0), 0, 0, 0, 0, -2 / (y1 - y0), 0, 0, 0, 0, 1, 0, -(x1 + x0) / (x1 - x0), (y1 + y0) / (y1 - y0), 0, 1]
}

/** Un fotograma de 1/60 s en el que todo nace en (−4,5, 40,5), sobre el suelo llano. */
const frame = (wind: WindGrid, now: number): ParticleFrame => ({
  now,
  zoom: 10,
  count: 1,
  wind,
  degreesPerPixel: 1e-4,
  matrix: view(-5, 40, -4, 41),
  spawn: () => [-4.5, 40.5],
  altitude: () => 0,
})

/** Un generador de números al azar fijo, para que las pruebas den siempre lo mismo. */
const fixed = (value: number) => () => value
/** Uno de verdad, pero con semilla (mulberry32). */
function seeded(seed: number) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}
/** Las partículas dentro de una caja en lon/lat. */
const inside = (particles: Particles, count: number, [west, south, east, north]: number[]) =>
  Array.from({ length: count }, (_, i) => particles.position(i)).filter(
    (at) => at && at[0] >= west! && at[0] <= east! && at[1] >= south! && at[1] <= north!,
  ).length

describe('las partículas del viento', () => {
  it('se mueven hacia donde sopla, 0,07 px por km/h en cada 1/60 s: el doble de deprisa con el doble de viento', () => {
    const moved = (kmh: number) => {
      const particles = new Particles(GROUND, fixed(0.5))
      const wind = uniformWind(kmh, 0)
      for (let i = 0; i <= 30; i++) particles.step(frame(wind, (i * 1000) / 60)) // nace, y 30 fotogramas
      const [lon, lat] = particles.position(0)!
      return [lon + 4.5, lat - 40.5]
    }
    // 30 fotogramas × 10 km/h × 0,07 px × 1e-4 °/px
    expect(moved(10)[0]).toBeCloseTo(0.0021, 6)
    expect(moved(20)[0]).toBeCloseTo(0.0042, 6)
    expect(moved(20)[1]).toBeCloseTo(0, 9)
  })

  it('la estela dura ~1 s, 30 puntos uno cada 1/30 s, y llega igual de lejos, a 60 Hz y a 165 Hz', () => {
    const run = (hz: number) => {
      const particles = new Particles(GROUND, fixed(0.99)) // vive ~3,3 s
      const wind = uniformWind(30, 0)
      for (let f = 0; f <= 2 * hz; f++) particles.step(frame(wind, (f * 1000) / hz)) // nace, y 2 s
      const trail = particles.trail(0)
      return {
        moved: particles.position(0)![0] + 4.5,
        points: trail.length,
        span: lonOf(trail.at(-1)![0]) - lonOf(trail[0]![0]),
      }
    }
    const [slow, fast] = [run(60), run(165)]
    expect(slow.points).toBe(30)
    expect(fast.points).toBe(30)
    // 29 tramos de 1/30 s: 29 × 2 fotogramas × 30 km/h × 0,07 px × 1e-4 °/px
    expect(slow.span).toBeCloseTo(0.01218, 5)
    expect(fast.span).toBeCloseTo(0.01218, 3)
    expect(slow.moved).toBeCloseTo(0.0252, 5) // 120 fotogramas de 1/60 s
    expect(Math.abs(fast.moved / slow.moved - 1)).toBeLessThan(0.03)
  })

  it('las que salen de la pantalla renacen dentro de lo que se ve, como mucho 150 por fotograma', () => {
    const random = seeded(1)
    const particles = new Particles(GROUND, random)
    const calm = uniformWind(0, 0)
    // Lejos una de otra: la pantalla tiene un margen del 10 %
    const [west, east] = [
      [-5, 40, -4.7, 40.3],
      [-4.3, 40.7, -4, 41],
    ]
    /** Un fotograma que ve una caja y hace nacer en ella. */
    const looking = ([w, s, e, n]: number[], f: number): ParticleFrame => ({
      ...frame(calm, (f * 1000) / 60),
      count: 1000,
      matrix: view(w!, s!, e!, n!),
      spawn: () => [w! + (e! - w!) * random(), s! + (n! - s!) * random()],
    })
    for (let f = 0; f < 7; f++) particles.step(looking(west, f)) // 7 × 150 ≥ 1.000
    expect(inside(particles, 1000, west)).toBe(1000)
    particles.step(looking(east, 7)) // la cámara salta al este: ninguna queda en la pantalla
    expect(inside(particles, 1000, east)).toBe(150)
    for (let f = 8; f < 14; f++) particles.step(looking(east, f))
    expect(inside(particles, 1000, east)).toBe(1000)
  })

  it('al alejar un nivel de zoom, renacen tres de cada cuatro: la vista abarca cuatro veces más', () => {
    const random = seeded(2)
    const particles = new Particles(GROUND, random)
    const calm = uniformWind(0, 0)
    const at = (zoom: number, f: number): ParticleFrame => ({
      ...frame(calm, (f * 1000) / 60),
      zoom,
      count: 1000,
      spawn: () => [-5 + random(), 40 + random()],
    })
    for (let f = 0; f < 7; f++) particles.step(at(10, f)) // 7 × 150 ≥ 1.000
    const before = Array.from({ length: 1000 }, (_, i) => particles.position(i))
    particles.step(at(9, 7))
    const kept = before.filter((p, i) => p && particles.position(i)?.[0] === p[0]).length
    expect(kept).toBeGreaterThan(200) // ~250, la cuarta parte
    expect(kept).toBeLessThan(300)
  })

  it('viven de 1 a 3,3 s y después renacen, con la estela de cero', () => {
    const particles = new Particles(GROUND, fixed(0)) // la vida más corta: 60 fotogramas, 1 s
    const wind = uniformWind(30, 0)
    for (let f = 0; f <= 60; f++) particles.step(frame(wind, (f * 1000) / 60))
    expect(particles.trail(0)).toHaveLength(30)
    particles.step(frame(wind, (61 * 1000) / 60))
    expect(particles.position(0)).toEqual([-4.5, 40.5])
    expect(particles.trail(0)).toHaveLength(0)
  })

  it('a 165 Hz, cada fotograma mueve un bloque, un tercio de las partículas, y solo ese cambia en la GPU', () => {
    const random = seeded(3)
    const particles = new Particles(GROUND, random)
    const wind = uniformWind(30, 0)
    const ranges = Array.from({ length: 120 }, (_, f) =>
      particles.step({ ...frame(wind, (f * 1000) / 165), count: 900, spawn: () => [-5 + random(), 40 + random()] }),
    )
    // Tras ~0,5 s, ya sabe que va a 165 Hz
    const last = ranges.slice(-3).sort((a, b) => a.first - b.first)
    expect(last).toEqual([
      { first: 0, end: 300 },
      { first: 300, end: 600 },
      { first: 600, end: 900 },
    ])
  })

  it('con el viento de otra hora, empiezan de cero: sin estelas, y todo cambia en la GPU', () => {
    const particles = new Particles(GROUND, fixed(0.5))
    const [before, after] = [uniformWind(20, 0), uniformWind(0, 20)]
    for (let f = 0; f < 20; f++) particles.step(frame(before, (f * 1000) / 60))
    expect(particles.trail(0)).toHaveLength(10)
    expect(particles.step(frame(after, (20 * 1000) / 60))).toEqual({ first: 0, end: GROUND.maxParticles })
    expect(particles.trail(0)).toHaveLength(0)
  })

  it('con el viento de la misma hora en otro objeto (la línea de tiempo arma de nuevo la malla del paso), siguen', () => {
    const particles = new Particles(GROUND, fixed(0.5))
    const wind = uniformWind(20, 0)
    for (let f = 0; f < 20; f++) particles.step(frame({ ...wind }, (f * 1000) / 60))
    expect(particles.trail(0)).toHaveLength(10)
  })

  it('tras una pausa (la capa apagada, la pestaña en segundo plano), también', () => {
    const particles = new Particles(GROUND, fixed(0.5))
    const wind = uniformWind(20, 0)
    for (let f = 0; f < 20; f++) particles.step(frame(wind, (f * 1000) / 60))
    particles.step(frame(wind, 5000))
    expect(particles.trail(0)).toHaveLength(0)
  })

  it('fuera de la malla del viento no nace ninguna', () => {
    const particles = new Particles(GROUND, fixed(0.5))
    particles.step({ ...frame(uniformWind(20, 0), 0), count: 10, spawn: () => [-3.5, 40.5] })
    expect(Array.from({ length: 10 }, (_, i) => particles.position(i))).toEqual(Array(10).fill(null))
  })

  it('la GPU recibe el último tramo, de su último punto a donde está la partícula, relativos al centro de la malla', () => {
    const particles = new Particles(GROUND, fixed(0.5))
    const wind = uniformWind(30, 10)
    for (let f = 0; f < 15; f++) particles.step(frame(wind, (f * 1000) / 60))
    const [ox, oy] = particles.origin
    const o = 0 * STATE_FLOATS
    const at = (k: number) => Array.from(particles.states.subarray(o + k, o + k + 3))
    const [lx, ly, lz] = particles.trail(0).at(-1)!
    expect(at(STATE.last)).toEqual([Math.fround(lx - ox), Math.fround(ly - oy), lz])
    const [lon, lat] = particles.position(0)!
    expect(at(STATE.head)[0]! + ox).toBeCloseTo(mercX(lon), 7)
    expect(at(STATE.head)[1]! + oy).toBeCloseTo(mercY(lat), 7)
  })
})
