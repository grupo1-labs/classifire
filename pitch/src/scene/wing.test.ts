import { readFileSync } from 'node:fs'
import { MathUtils, Vector3 } from 'three'
import { describe, expect, it } from 'vitest'
import { DEFAULT_BLEND } from '../deck/deck'
import { framingAt } from '../deck/framing'
import { FPS, animate } from '../deck/timeline'
import { slides } from '../slides'
import { onScreen } from '../testing/screen'
import { SUN_DIRECTION, surfacePoint } from './coords'
import { CLOSING_FRAMES, CLOSING_KEYS, CLOSING_PASS, CROSSING_PASS, SENTINEL_PASS, closingFraming, sentinelFraming } from './framings'
import { satelliteAttitude, satellitePosition } from './orbit'
import { wingAngle } from './wing'

interface Gltf {
  nodes: { name?: string; translation?: [number, number, number]; mesh?: number }[]
  meshes: { primitives: { attributes: { POSITION: number }; material?: number }[] }[]
  accessors: { min?: number[]; max?: number[] }[]
  materials: { name?: string }[]
}

/** El JSON del GLB del satélite (pitch/scripts/sentinel2.py): el primer trozo, tras la cabecera. */
const model = (() => {
  const data = readFileSync(new URL('../../public/models/sentinel2.glb', import.meta.url))
  return JSON.parse(data.subarray(20, 20 + data.readUInt32LE(12)).toString('utf8')) as Gltf
})()

function node(name: string) {
  const found = model.nodes.find((n) => n.name === name)
  if (!found) throw new Error(`El GLB no trae el nodo ${name}`)
  return found
}

const offset = (name: string) => new Vector3(...(node(name).translation ?? [0, 0, 0]))

/** La caja de los vértices de una malla del GLB, o solo de los de un material. */
function bounds(name: string, material?: string) {
  const min = new Vector3(Infinity, Infinity, Infinity)
  const max = new Vector3(-Infinity, -Infinity, -Infinity)
  for (const primitive of model.meshes[node(name).mesh!]!.primitives) {
    if (material && model.materials[primitive.material!]?.name !== material) continue
    const accessor = model.accessors[primitive.attributes.POSITION]!
    min.min(new Vector3(...accessor.min!))
    max.max(new Vector3(...accessor.max!))
  }
  return { min, max, size: max.clone().sub(min) }
}

/** Las cuatro esquinas del ala, en la escena, en ese segundo de la pasada: girada hacia el Sol. */
function wingCorners(seconds: number): Vector3[] {
  const { min, max } = bounds('paneles')
  const attitude = satelliteAttitude(seconds)
  return [min.x, max.x].flatMap((x) =>
    [min.y, max.y].map((y) =>
      new Vector3(x, y, 0)
        .applyAxisAngle(new Vector3(0, 1, 0), wingAngle(attitude))
        .add(offset('ala'))
        .applyQuaternion(attitude)
        .add(satellitePosition(seconds)),
    ),
  )
}

const seconds = (pass: { from: number; to: number }) => Array.from({ length: 13 }, (_, i) => pass.from + ((pass.to - pass.from) * i) / 12)

/** Unos fotogramas del cierre: su tramo y, después, las preguntas (hasta 10 min), con la pasada ya parada. */
const closingFrames = [...Array.from({ length: 13 }, (_, i) => (i * CLOSING_FRAMES) / 12), 10 * 60 * FPS]

describe('el modelo de Sentinel-2', () => {
  it('mide lo publicado: 3,4 m de largo y un ala de tres paneles de 2,2 m que ocupan 4,1 m', () => {
    expect(bounds('cuerpo').size.x).toBeCloseTo(3.4, 1)
    const cells = bounds('paneles', 'celdas').size
    expect(cells.x).toBeCloseTo(2.2, 2)
    expect(cells.y).toBeCloseTo(4.1, 1)
  })

  it('lleva el ala a la izquierda del vuelo (el lado del Sol) y el ojo del MSI delante y bajo el cuerpo', () => {
    expect(offset('ala').y).toBeGreaterThan(bounds('cuerpo').max.y - 0.2)
    const eye = offset('msi_ojo')
    expect(eye.x).toBeGreaterThan(0)
    expect(eye.z).toBeLessThan(bounds('cuerpo').min.z + 0.05)
  })
})

describe('wingAngle', () => {
  it('deja las celdas de cara al Sol en las pasadas de Sentinel-2, la clave y el cierre', () => {
    for (const pass of [SENTINEL_PASS, CROSSING_PASS, CLOSING_PASS]) {
      for (const s of seconds(pass)) {
        const attitude = satelliteAttitude(s)
        const normal = new Vector3(0, 0, 1).applyAxisAngle(new Vector3(0, 1, 0), wingAngle(attitude)).applyQuaternion(attitude)
        // gira sobre un solo eje (Y): lo mejor que puede hacer es quedarse a lo que el Sol se sale de su plano
        // de giro (el de la órbita), unos 19°
        const outOfPlane = Math.asin(Math.abs(SUN_DIRECTION.clone().applyQuaternion(attitude.clone().invert()).y))
        expect(MathUtils.radToDeg(normal.angleTo(SUN_DIRECTION))).toBeCloseTo(MathUtils.radToDeg(outOfPlane), 1)
        expect(MathUtils.radToDeg(outOfPlane)).toBeLessThan(25)
      }
    }
  })

  it('deja el ala entera en pantalla y a la derecha del texto en Sentinel-2 y en el cierre (16:9 y 4:3)', () => {
    for (const aspect of [16 / 9, 4 / 3]) {
      for (const frame of closingFrames) {
        for (const corner of wingCorners(animate(frame, CLOSING_KEYS))) {
          const p = onScreen(closingFraming(frame), corner, aspect)
          expect(p.z).toBeLessThan(1)
          expect(p.x).toBeGreaterThan(-0.2) // el texto ocupa el 40 % izquierdo de la pantalla
          expect(p.x).toBeLessThan(1)
          expect(Math.abs(p.y)).toBeLessThan(1)
        }
      }
      for (const s of seconds(SENTINEL_PASS)) {
        for (const corner of wingCorners(s)) {
          const p = onScreen(framingAt(sentinelFraming, (s - SENTINEL_PASS.from) * FPS, 0), corner, aspect)
          expect(p.z).toBeLessThan(1)
          expect(p.x).toBeGreaterThan(-0.2)
          expect(p.x).toBeLessThan(1)
          expect(Math.abs(p.y)).toBeLessThan(1)
        }
      }
    }
  })
})

/** La Península a grandes rasgos (latitud, longitud): sus cabos y los dos extremos de los Pirineos. */
const IBERIA = [
  [43.79, -7.69], // Estaca de Bares, el norte
  [43.37, -1.79], // Hendaya
  [42.32, 3.32], // el cabo de Creus, el este
  [36.72, -2.19], // el cabo de Gata
  [36.01, -5.6], // Tarifa, el sur
  [37.02, -8.99], // el cabo de San Vicente
  [38.78, -9.5], // el cabo da Roca, el oeste
  [42.88, -9.27], // Finisterre
] as const

/** Las esquinas de la caja del cuerpo del satélite, en la escena, en ese segundo de la pasada. */
function bodyCorners(seconds: number): Vector3[] {
  const { min, max } = bounds('cuerpo')
  const attitude = satelliteAttitude(seconds)
  return [min.x, max.x].flatMap((x) =>
    [min.y, max.y].flatMap((y) => [min.z, max.z].map((z) => new Vector3(x, y, z).applyQuaternion(attitude).add(satellitePosition(seconds)))),
  )
}

/** Lo que ocupan unos puntos en la pantalla. */
function extent(points: Vector3[]) {
  const xs = points.map((p) => p.x)
  const ys = points.map((p) => p.y)
  return { left: Math.min(...xs), right: Math.max(...xs), bottom: Math.min(...ys), top: Math.max(...ys) }
}

describe('el cierre', () => {
  const closing = slides.find((s) => s.id === 'cierre')!
  /** Desde que llega la cámara (en los segundos de su blend), cuando la escena está más abajo, hasta las preguntas. */
  const arrival = (closing.blend ?? DEFAULT_BLEND) * FPS
  const shown = [arrival, ...closingFrames.filter((frame) => frame > arrival)]

  it('deja la Península en el centro de lo que se ve a la derecha del texto, sin que el satélite la tape (16:9 y 4:3)', () => {
    for (const aspect of [16 / 9, 4 / 3]) {
      for (const frame of shown) {
        const framing = closingFraming(frame)
        // el centro de la escena, junto a Madrid
        const scene = onScreen(framing, new Vector3(0, 0, 0), aspect)
        expect(scene.x).toBeGreaterThan(-0.1)
        expect(scene.x).toBeLessThan(0.35)
        expect(scene.y).toBeGreaterThan(-0.35)
        expect(scene.y).toBeLessThan(0.25)
        const seconds = animate(frame, CLOSING_KEYS)
        const peninsula = extent(IBERIA.map(([lat, lon]) => onScreen(framing, surfacePoint(lat, lon), aspect)))
        const satellite = extent([...bodyCorners(seconds), ...wingCorners(seconds)].map((p) => onScreen(framing, p, aspect)))
        const apart =
          peninsula.right < satellite.left ||
          satellite.right < peninsula.left ||
          peninsula.top < satellite.bottom ||
          satellite.top < peninsula.bottom
        expect(apart).toBe(true)
        // cuando la pasada se para, la Península se ve entera, a la derecha del texto (el 40 % izquierdo)
        if (frame < CLOSING_FRAMES) continue
        expect(peninsula.left).toBeGreaterThan(-0.2)
        expect(peninsula.right).toBeLessThan(0.95)
        expect(peninsula.bottom).toBeGreaterThan(-0.95)
      }
    }
  })
})
