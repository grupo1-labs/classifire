import { readFileSync } from 'node:fs'
import { MathUtils, Ray, Sphere, Vector3 } from 'three'
import { describe, expect, it } from 'vitest'
import { toVector } from '../deck/framing'
import { FPS, animate } from '../deck/timeline'
import { cameraFor, groundCorners, onScreen } from '../testing/screen'
import { pixelToScene, type EmsPerimeter } from './emsComparison'
import { EARTH_CENTER, EARTH_RADIUS, ORBIT_ALTITUDE, SURROUNDINGS, altitude, surfacePoint } from './coords'
import {
  CLOSING_FRAMES,
  CLOSING_KEYS,
  COVER_FRAMES,
  coverFraming,
  FIRE_ORBIT,
  FIRE_ORBIT_FRAMES,
  FIRE_TEXT_ROOM,
  PENINSULA,
  PROBLEM,
  RESULTS,
  closingFraming,
  fireFraming,
} from './framings'
import { satellitePosition } from './orbit'
import { FIRES, cardBox, type FiresFile } from './threeFires'

describe('coverFraming', () => {
  it('no se aleja de la Península: el incendio sigue en pantalla, a la derecha del título, durante toda la portada (16:9 y 4:3)', () => {
    for (const aspect of [16 / 9, 4 / 3]) {
      for (let frame = 0; frame <= COVER_FRAMES; frame += COVER_FRAMES / 120) {
        const fire = onScreen(coverFraming(frame), new Vector3(0, 0, 0), aspect)
        expect(fire.z).toBeLessThan(1)
        expect(fire.x).toBeGreaterThan(0)
        expect(fire.x).toBeLessThan(0.9)
        expect(Math.abs(fire.y)).toBeLessThan(0.8)
        // y de frente: la cámara no lo ve rasante, desde el borde del globo (al empezar, 10°)
        const toCamera = toVector(coverFraming(frame).position).normalize()
        expect(MathUtils.radToDeg(toCamera.angleTo(new Vector3(0, 0, 1)))).toBeLessThan(15)
      }
    }
  })

  it('se mueve: la Tierra no se queda quieta mientras se espera', () => {
    const start = toVector(coverFraming(0).position)
    expect(toVector(coverFraming(30 * FPS).position).distanceTo(start)).toBeGreaterThan(100)
  })
})

describe('fireFraming', () => {
  it('rodea el humo despacio, siempre a la misma distancia y altura', () => {
    const start = fireFraming(0)
    const later = fireFraming(FIRE_ORBIT_FRAMES / 10)
    for (const framing of [start, later]) {
      expect(toVector(framing.position).distanceTo(FIRE_ORBIT.center)).toBeCloseTo(FIRE_ORBIT.distance)
      // mira al centro, desplazado en horizontal lo justo para dejar sitio al texto
      expect(toVector(framing.target).z).toBeCloseTo(FIRE_ORBIT.center.z)
      expect(toVector(framing.target).distanceTo(FIRE_ORBIT.center)).toBeCloseTo(FIRE_TEXT_ROOM)
    }
    expect(toVector(later.position).z).toBeCloseTo(toVector(start.position).z)
    expect(toVector(later.position).distanceTo(toVector(start.position))).toBeGreaterThan(10)
  })

  it('mira en oblicuo (vista 3D) y no deja ver más allá del mosaico Sentinel-2 en toda la órbita', () => {
    const halfWidth = (SURROUNDINGS.width / 2) * 0.92
    const halfHeight = (SURROUNDINGS.height / 2) * 0.92
    for (let frame = 0; frame <= FIRE_ORBIT_FRAMES; frame += FIRE_ORBIT_FRAMES / 24) {
      const framing = fireFraming(frame)
      const p = toVector(framing.position)
      const t = toVector(framing.target)
      expect(Math.hypot(p.x - t.x, p.y - t.y)).toBeGreaterThan(100)
      for (const corner of groundCorners(framing)) {
        expect(Math.abs(corner.x - SURROUNDINGS.center.x)).toBeLessThan(halfWidth)
        expect(Math.abs(corner.y - SURROUNDINGS.center.y)).toBeLessThan(halfHeight)
      }
    }
  })
})

describe('PROBLEM', () => {
  it('mira en vertical, como el satélite, y más cerca que el incendio', () => {
    const p = toVector(PROBLEM.position)
    const t = toVector(PROBLEM.target)
    expect(Math.hypot(p.x - t.x, p.y - t.y)).toBeLessThan(1e-6)
    expect(p.z - t.z).toBeLessThan(FIRE_ORBIT.distance)
  })
})

describe('RESULTS', () => {
  const ems = JSON.parse(readFileSync(new URL('../../public/ems-26jul.json', import.meta.url), 'utf8')) as EmsPerimeter
  const mapped = ems.mapped.flat(2).map(([col, row]) => pixelToScene(col, row))
  const box = {
    west: Math.min(...mapped.map((p) => p.x)),
    east: Math.max(...mapped.map((p) => p.x)),
    south: Math.min(...mapped.map((p) => p.y)),
    north: Math.max(...mapped.map((p) => p.y)),
  }

  it('mira en vertical y con el norte arriba, como el visor de la app', () => {
    const p = toVector(RESULTS.position)
    const t = toVector(RESULTS.target)
    expect(Math.hypot(p.x - t.x, p.y - t.y)).toBeLessThan(1e-6)
    expect(p.z).toBeGreaterThan(t.z)
  })

  it('enseña entera la zona que cartografió EMS, grande y a la derecha del texto', () => {
    // el suelo de esa zona está entre 0 y 40 unidades (hasta 1600 m, exagerados ×2,5)
    const corners = [0, 40].flatMap((z) => [
      new Vector3(box.west, box.south, z),
      new Vector3(box.east, box.south, z),
      new Vector3(box.west, box.north, z),
      new Vector3(box.east, box.north, z),
    ])
    const screen = corners.map((c) => onScreen(RESULTS, c))
    for (const s of screen) {
      expect(s.x).toBeGreaterThan(-0.2) // el texto ocupa el 40 % izquierdo de la pantalla
      expect(s.x).toBeLessThan(0.97)
      expect(Math.abs(s.y)).toBeLessThan(0.9)
    }
    // grande: por su lado mayor ocupa más de media pantalla (la del 26 jul es más alta que ancha)
    const extent = (key: 'x' | 'y') => Math.max(...screen.map((s) => s[key])) - Math.min(...screen.map((s) => s[key]))
    expect(Math.max(extent('x'), extent('y'))).toBeGreaterThan(1)
  })
})

describe('PENINSULA', () => {
  const file = JSON.parse(readFileSync(new URL('../../public/fires/fires.json', import.meta.url), 'utf8')) as FiresFile
  /** La costa de la Península por sus cabos, en grados (lon, lat). */
  const COAST: [number, number][] = [
    [-9.5, 38.78], // Cabo da Roca
    [-9.3, 42.9], // Fisterra
    [-7.69, 43.79], // Estaca de Bares
    [-1.79, 43.39], // Hondarribia
    [3.32, 42.32], // Cap de Creus
    [0.23, 38.8], // Cabo de San Antonio
    [-2.19, 36.72], // Cabo de Gata
    [-5.6, 36.0], // Tarifa
  ]
  // como lo ve la pantalla: x de 0 a 1 desde la izquierda e y de 0 a 1 desde arriba
  const at = (lon: number, lat: number, aspect: number) => {
    const p = onScreen(PENINSULA, surfacePoint(lat, lon), aspect)
    return { x: (p.x + 1) / 2, y: (1 - p.y) / 2, z: p.z }
  }
  const SCREENS = [
    { width: 1920, height: 1080 },
    { width: 1024, height: 768 },
  ]

  it('mira en vertical y con el norte arriba', () => {
    const p = toVector(PENINSULA.position)
    const t = toVector(PENINSULA.target)
    expect(p.clone().sub(t).normalize().dot(t.clone().sub(EARTH_CENTER).normalize())).toBeCloseTo(1, 6)
    for (const [lon, lat] of COAST) expect(at(lon, lat + 0.5, 16 / 9).y).toBeLessThan(at(lon, lat, 16 / 9).y)
  })

  it('enseña la Península entera entre la capa de texto (la mitad izquierda) y las tarjetas, grande (16:9 y 4:3)', () => {
    for (const screen of SCREENS) {
      const aspect = screen.width / screen.height
      const cards = cardBox(0, screen).left / screen.width
      const coast = COAST.map(([lon, lat]) => at(lon, lat, aspect))
      for (const p of coast) {
        expect(p.z).toBeLessThan(1)
        expect(p.x).toBeGreaterThan(0.5)
        expect(p.x).toBeLessThan(cards)
        expect(p.y).toBeGreaterThan(0.05)
        expect(p.y).toBeLessThan(0.95)
      }
      // grande: de Roca a Creus, más de un tercio del ancho
      expect(Math.max(...coast.map((p) => p.x)) - Math.min(...coast.map((p) => p.x))).toBeGreaterThan(0.33)
    }
  })

  it('ninguna marca cae bajo la capa de texto ni bajo las tarjetas, y cada una queda a la izquierda de la suya (16:9 y 4:3)', () => {
    for (const screen of SCREENS) {
      const aspect = screen.width / screen.height
      for (const [slot, said] of FIRES.entries()) {
        const fire = file.fires.find((f) => f.slug === said.slug)!
        const p = at(fire.lon, fire.lat, aspect)
        const card = cardBox(slot, screen)
        expect(p.x * screen.width).toBeGreaterThan(screen.width * 0.52)
        expect(p.x * screen.width).toBeLessThan(card.left - 4 * (card.width / 9))
        for (const other of FIRES.keys()) {
          const box = cardBox(other, screen)
          const inside = p.x * screen.width > box.left && p.y * screen.height > box.top && p.y * screen.height < box.top + box.height
          expect(inside).toBe(false)
        }
      }
    }
  })
})

describe('closingFraming', () => {
  const frames = Array.from({ length: 13 }, (_, i) => (i * CLOSING_FRAMES) / 12)

  it('sigue a Sentinel-2 por su órbita, a unos metros de él y por encima, durante todo el tramo', () => {
    for (const frame of frames) {
      const camera = toVector(closingFraming(frame).position)
      const distance = camera.distanceTo(satellitePosition(animate(frame, CLOSING_KEYS)))
      expect(distance).toBeGreaterThan(10)
      expect(distance).toBeLessThan(60)
      expect(altitude(camera)).toBeGreaterThan(ORBIT_ALTITUDE)
    }
  })

  it('deja el satélite a la derecha del texto y el horizonte de la Tierra cruzando el encuadre', () => {
    const earth = new Sphere(EARTH_CENTER, EARTH_RADIUS)
    for (const frame of frames) {
      const framing = closingFraming(frame)
      const satellite = onScreen(framing, satellitePosition(animate(frame, CLOSING_KEYS)))
      expect(satellite.x).toBeGreaterThan(0.1)
      expect(satellite.x).toBeLessThan(0.85)
      expect(Math.abs(satellite.y)).toBeLessThan(0.7)
      const camera = cameraFor(framing)
      const ray = (y: number) => {
        const direction = new Vector3(0, y, 0.5).unproject(camera).sub(camera.position).normalize()
        return new Ray(camera.position.clone(), direction)
      }
      expect(ray(-0.9).intersectsSphere(earth)).toBe(true) // abajo, la Tierra
      expect(ray(0.9).intersectsSphere(earth)).toBe(false) // arriba, el espacio
    }
  })
})
