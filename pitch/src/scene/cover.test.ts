import { Vector3 } from 'three'
import { describe, expect, it } from 'vitest'
import { cameraFor } from '../testing/screen'
import { SURROUNDINGS } from './coords'
import { FLOOR, SOLID_SURROUNDINGS, surroundingsFillView } from './cover'
import { ANALYSIS, CLOSING_FRAMES, FIRE_ORBIT_FRAMES, PROBLEM, RESULTS, closingFraming, coverFraming, fireFraming } from './framings'
import type { Framing } from '../deck/framing'

const ASPECTS = [16 / 9, 4 / 3]

/** Dónde corta el plano `FLOOR` cada rayo de una rejilla de n × n sobre la pantalla (null si alguno no lo corta). */
function floorHits(framing: Framing, aspect: number, n = 21): Vector3[] | null {
  const camera = cameraFor(framing, aspect)
  const hits: Vector3[] = []
  for (let i = 0; i < n; i++) {
    for (let j = 0; j < n; j++) {
      const ray = new Vector3((2 * i) / (n - 1) - 1, (2 * j) / (n - 1) - 1, 0.5).unproject(camera).sub(camera.position)
      if (ray.z >= 0) return null
      hits.push(camera.position.clone().addScaledVector(ray, (FLOOR - camera.position.z) / ray.z))
    }
  }
  return hits
}

const solid = ({ x, y }: Vector3) =>
  x > SOLID_SURROUNDINGS.west && x < SOLID_SURROUNDINGS.east && y > SOLID_SURROUNDINGS.south && y < SOLID_SURROUNDINGS.north

describe('surroundingsFillView', () => {
  it('en las vistas en vertical sobre la escena (el problema y la clave, el análisis, cómo funciona y resultados), el entorno llena el encuadre', () => {
    for (const framing of [PROBLEM, ANALYSIS, RESULTS]) {
      for (const aspect of ASPECTS) expect(surroundingsFillView(cameraFor(framing, aspect))).toBe(true)
    }
  })

  it('desde el espacio no: se ven el globo, la atmósfera y el cielo', () => {
    expect(surroundingsFillView(cameraFor(coverFraming(0)))).toBe(false)
    expect(surroundingsFillView(cameraFor(closingFraming(CLOSING_FRAMES / 2)))).toBe(false)
  })

  it('si se ve el horizonte, no', () => {
    expect(surroundingsFillView(cameraFor({ position: [0, 0, 600], target: [0, 2000, 400], lens: 35 }))).toBe(false)
  })

  it('si el encuadre llega al borde que se funde con el globo, o la cámara está fuera del entorno, no', () => {
    const east = SURROUNDINGS.center.x + SURROUNDINGS.width / 2
    expect(surroundingsFillView(cameraFor({ position: [east - 150, 0, 600], target: [east - 150, 0, 0], lens: 35 }))).toBe(false)
    expect(surroundingsFillView(cameraFor({ position: [east + 300, 0, 600], target: [east - 300, 0, 0], lens: 35 }))).toBe(false)
  })

  it('cuando dice que sí, todo el encuadre cae en el entorno opaco, también en la órbita del incendio', () => {
    const framings = [PROBLEM, ANALYSIS, RESULTS]
    for (let frame = 0; frame <= FIRE_ORBIT_FRAMES; frame += FIRE_ORBIT_FRAMES / 48) framings.push(fireFraming(frame))
    let filled = 0
    for (const framing of framings) {
      for (const aspect of ASPECTS) {
        if (!surroundingsFillView(cameraFor(framing, aspect))) continue
        filled += 1
        const hits = floorHits(framing, aspect)
        expect(hits).not.toBeNull()
        for (const hit of hits!) expect(solid(hit)).toBe(true)
      }
    }
    // y la prueba no es vacía: además de las vistas en vertical, parte de la órbita del incendio
    expect(filled).toBeGreaterThan(2 * 3)
  })
})
