import { Box2, MathUtils, Ray, Sphere, Vector2, Vector3 } from 'three'
import { describe, expect, it } from 'vitest'
import { toVector } from '../deck/framing'
import { FPS } from '../deck/timeline'
import { cameraFor, onScreen } from '../testing/screen'
import { EARTH_CENTER, EARTH_RADIUS, ORBIT_ALTITUDE, POLE } from './coords'
import {
  COVER_CROSSING,
  COVER_LAP,
  COVER_ORBIT_SHIFT,
  COVER_SATELLITE_SCALE,
  coverLineAttitude,
  coverOrbitSeconds,
  coverSatelliteAttitude,
  coverSatellitePosition,
} from './coverOrbit'
import { COVER_FRAMES, coverFraming } from './framings'
import { ORBIT_PERIOD, satellitePosition } from './orbit'

const ORBIT_RADIUS = EARTH_RADIUS + ORBIT_ALTITUDE
const earth = new Sphere(EARTH_CENTER, EARTH_RADIUS)

/** El satélite de la portada en ese fotograma: dónde está y si lo tapa la Tierra o está delante de ella. */
function seen(frame: number) {
  const camera = toVector(coverFraming(frame).position)
  const satellite = coverSatellitePosition(coverOrbitSeconds(frame))
  const hit = new Ray(camera, satellite.clone().sub(camera).normalize()).intersectSphere(earth, new Vector3())
  const behind = hit !== null && hit.distanceTo(camera) < satellite.distanceTo(camera)
  return { satellite, hidden: behind, overGlobe: hit !== null && !behind }
}

/** Si se ve en ese fotograma: delante de la Tierra o junto a ella, y dentro del encuadre. */
function inView(frame: number, aspect: number) {
  const { satellite, hidden } = seen(frame)
  const p = onScreen(coverFraming(frame), satellite, aspect)
  return !hidden && Math.abs(p.x) < 1 && Math.abs(p.y) < 1
}

/** La caja del satélite en metros, con el ala en cualquier ángulo (el GLB, ver wing.test.ts): sale por la izquierda (+Y). */
const SATELLITE_BOX = [-1.7, 1.7].flatMap((x) => [-1.2, 5.6].flatMap((y) => [-1.3, 1.3].map((z) => new Vector3(x, y, z))))

/**
 * Lo que tapa en pantalla el satélite de la portada en ese fotograma, en píxeles desde arriba a la izquierda, con ese
 * ancho y esa proporción, y si va por delante del globo. Null si no se ve: detrás de la Tierra o fuera del encuadre.
 */
function satelliteBox(frame: number, width: number, aspect: number) {
  const { satellite, hidden, overGlobe } = seen(frame)
  const camera = cameraFor(coverFraming(frame), aspect)
  const center = satellite.clone().project(camera)
  if (hidden || Math.abs(center.x) > 1.2 || Math.abs(center.y) > 1.2) return null
  const attitude = coverSatelliteAttitude(coverOrbitSeconds(frame))
  const height = width / aspect
  const box = new Box2().setFromPoints(
    SATELLITE_BOX.map((corner) => {
      const p = corner.clone().multiplyScalar(COVER_SATELLITE_SCALE).applyQuaternion(attitude).add(satellite).project(camera)
      return new Vector2(((p.x + 1) / 2) * width, ((1 - p.y) / 2) * height)
    }),
  )
  return { box, overGlobe }
}

/**
 * Lo que ocupan en la portada el título, el subtítulo (su primera línea, la larga) y el QR, medido en Chrome a 1920 × 1080,
 * 1366 × 768, 1600 × 1200 y 1024 × 768. En rem, que son el 1,25 % del ancho (index.css): desde la izquierda (en
 * negativo, desde la derecha) y desde abajo.
 */
const COVER_TEXT = {
  título: { left: 5, right: 31, bottom: 10, top: 18 },
  subtítulo: { left: 5, right: 44, bottom: 5, top: 9 },
  QR: { left: -13, right: -5, bottom: 5, top: 14.75 },
}

function textBox({ left, right, bottom, top }: (typeof COVER_TEXT)[keyof typeof COVER_TEXT], width: number, aspect: number): Box2 {
  const rem = 0.0125 * width
  const x = (r: number) => (r >= 0 ? r * rem : width + r * rem)
  const height = width / aspect
  return new Box2(new Vector2(x(left), height - top * rem), new Vector2(x(right), height - bottom * rem))
}

describe('la órbita de la portada', () => {
  it('es la de orbit.ts girada COVER_ORBIT_SHIFT alrededor del eje de los polos (con 0, la pasada de la escena), a 786 km', () => {
    for (const seconds of [-1500, -300, 0, 600, 2400]) {
      const position = coverSatellitePosition(seconds)
      const unshifted = position.clone().sub(EARTH_CENTER).applyAxisAngle(POLE, -COVER_ORBIT_SHIFT).add(EARTH_CENTER)
      expect(unshifted.distanceTo(satellitePosition(seconds))).toBeLessThan(1e-6)
      expect(position.distanceTo(EARTH_CENTER)).toBeCloseTo(ORBIT_RADIUS, 3)
    }
  })

  it('lleva el MSI (−Z) al nadir y el morro (+X) hacia donde vuela', () => {
    for (const seconds of [-900, 0, 1200]) {
      const attitude = coverSatelliteAttitude(seconds)
      const position = coverSatellitePosition(seconds)
      const nadir = EARTH_CENTER.clone().sub(position).normalize()
      const heading = coverSatellitePosition(seconds + 0.01).sub(position).normalize()
      expect(new Vector3(0, 0, -1).applyQuaternion(attitude).dot(nadir)).toBeCloseTo(1, 5)
      expect(new Vector3(1, 0, 0).applyQuaternion(attitude).dot(heading)).toBeCloseTo(1, 5)
    }
  })

  it('la línea pasa por el satélite y la estela queda detrás de él, por donde acaba de pasar', () => {
    const step = 0.02 // radianes: unos 19 s de órbita
    for (const seconds of [-900, 0, 1200]) {
      const line = coverLineAttitude(seconds)
      const at = (angle: number) =>
        new Vector3(Math.cos(angle), Math.sin(angle), 0).multiplyScalar(ORBIT_RADIUS).applyQuaternion(line).add(EARTH_CENTER)
      expect(at(0).distanceTo(coverSatellitePosition(seconds))).toBeLessThan(1e-6)
      expect(at(-step).distanceTo(coverSatellitePosition(seconds - (step / (2 * Math.PI)) * ORBIT_PERIOD))).toBeLessThan(1e-3)
    }
  })

  it('da una vuelta en COVER_LAP segundos de portada', () => {
    const start = coverSatellitePosition(coverOrbitSeconds(0))
    expect(coverSatellitePosition(coverOrbitSeconds(COVER_LAP * FPS)).distanceTo(start)).toBeLessThan(1e-3)
    expect(coverSatellitePosition(coverOrbitSeconds((COVER_LAP / 2) * FPS)).distanceTo(start)).toBeGreaterThan(EARTH_RADIUS)
    // sin saltos: por detrás de la Tierra, en un fotograma avanza menos de 8°
    for (let frame = 0; frame < COVER_LAP * FPS; frame++) {
      const step = coverSatellitePosition(coverOrbitSeconds(frame + 1)).distanceTo(coverSatellitePosition(coverOrbitSeconds(frame)))
      expect(step).toBeLessThan(ORBIT_RADIUS * MathUtils.degToRad(8))
    }
  })

  it('al final del tramo cruza el globo: así lo enseñan la portada quieta, `npm run snap -- portada` y el PDF', () => {
    expect(seen(COVER_FRAMES).overGlobe).toBe(true)
  })

  it('al empezar está detrás de la Tierra; pasa por la latitud del incendio en COVER_CROSSING; a 16:9 sale de la pantalla unos 3 s por vuelta', () => {
    expect(seen(0).hidden).toBe(true)
    expect(coverSatellitePosition(coverOrbitSeconds(COVER_CROSSING * FPS)).distanceTo(coverSatellitePosition(0))).toBeLessThan(100)
    // los segundos fuera de la pantalla en una vuelta, en pasos de un fotograma
    const away = (aspect: number) => {
      let frames = 0
      for (let frame = 0; frame < COVER_LAP * FPS; frame++) if (!inView(frame, aspect)) frames++
      return frames / FPS
    }
    expect(away(16 / 9)).toBeGreaterThan(2.7)
    expect(away(16 / 9)).toBeLessThan(3.3)
    expect(away(4 / 3)).toBeLessThan(away(16 / 9))
  })

  it('no tapa el título ni el QR en toda la portada (16:9 y 4:3), y mide unos 100 px a 1920 de ancho', () => {
    let largest = 0
    for (const aspect of [16 / 9, 4 / 3]) {
      for (let frame = 0; frame <= COVER_FRAMES; frame += FPS / 4) {
        const seenBox = satelliteBox(frame, 1920, aspect)
        if (!seenBox) continue
        const { box, overGlobe } = seenBox
        if (overGlobe) largest = Math.max(largest, box.getSize(new Vector2()).x)
        for (const [name, text] of Object.entries(COVER_TEXT)) {
          expect(box.intersectsBox(textBox(text, 1920, aspect)), `${name} a los ${frame / FPS} s (${aspect.toFixed(2)})`).toBe(false)
        }
      }
    }
    // la caja con el ala en cualquier ángulo es algo mayor que el satélite
    expect(largest).toBeGreaterThan(90)
    expect(largest).toBeLessThan(140)
  })
})
