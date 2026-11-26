import { beforeEach, describe, expect, it } from 'vitest'

import {
  type CameraMap,
  clearView,
  closeZoom,
  EXAGGERATION,
  FLIGHT_TILE_LOD,
  flightMs,
  ORBIT_DEG_PER_S,
  reliefExaggeration,
  roadBox,
  settlementBox,
  settlementView,
  ZONE_PITCH,
  ZoneCamera,
} from './camera'
import type { MapCamera } from './cameraMessage'
import { type LonLat, toMercator } from './mercator'
import { TILE_LOD } from './terrain'
import type { FireZone } from './zones'

/** Una zona en esta caja, con este centro. Para la cámara solo cuentan los dos. */
function zone(name: string, center: LonLat, box: FireZone['box']): FireZone {
  return { name, namedAfter: null, center, box, burned: null, fire: null, nearbyCount: null }
}

/** Las dos zonas del incendio de la Sierra Oeste, a ~27 km: las que salen de la descarga analítica del 24 jul. */
const WEST = zone('Oeste', [-4.6364, 40.3871], [-4.785, 40.344, -4.447, 40.456])
const EAST = zone('Este', [-4.3212, 40.3292], [-4.397, 40.253, -4.225, 40.424])
/** La huella de esa imagen, de ~85 × 52 km: la vista inicial la encuadra. */
const FOOTPRINT: [LonLat, LonLat] = [
  [-5.0049, 40.1386],
  [-3.9955, 40.611],
]

/** La pantalla de 2560 px en la que se midió la maqueta. */
const WIDTH = 2560
const HEIGHT = 1340
const FRAME_MS = 1000 / 60

const mercatorX = (lon: number) => toMercator([lon, 0])[0]
const mercatorY = (lat: number) => toMercator([0, lat])[1]

/** El reloj de los fotogramas: cada `tick` pasa un fotograma y llama a lo que lo esperaba. Como en Chrome, un clic
 *  entre dos `tick` se atiende al empezar el fotograma siguiente, y lo que pide corre en ese mismo fotograma: con su
 *  hora, que es anterior al clic. */
class Frames {
  time = 1000
  private waiting = new Map<number, (now: number) => void>()
  private next = 1
  request = (callback: (now: number) => void) => {
    this.waiting.set(this.next, callback)
    return this.next++
  }
  cancel = (id: number) => void this.waiting.delete(id)
  tick(ms = FRAME_MS) {
    this.time += ms
    const due = [...this.waiting.values()]
    this.waiting.clear()
    for (const callback of due) callback(this.time)
  }
}

/** Un mapa de MapLibre de mentira: la cámara, lo que pide cada fotograma y el encuadre de una caja, como MapLibre
 *  (`cameraForBounds`: en vertical y al norte). */
class FakeMap implements CameraMap {
  camera: MapCamera
  /** La altura del centro de la cámara (`elevation` de MapLibre), en m. */
  elevation = 0
  /** El margen de la cámara (`padding`), si se ha puesto. */
  padding: unknown = null
  /** Las cámaras que se han puesto, con el instante y la altura del centro. */
  log: { time: number; camera: MapCamera; elevation: number }[] = []
  lod: [number, number][] = []
  stops = 0
  canvas = new EventTarget()
  private moveStart = new Set<(event: { originalEvent?: unknown }) => void>()
  private frames: Frames

  constructor(frames: Frames, camera: MapCamera) {
    this.frames = frames
    this.camera = camera
  }
  getCenter = () => ({ lng: this.camera.center[0], lat: this.camera.center[1] })
  getZoom = () => this.camera.zoom
  getPitch = () => this.camera.pitch
  getBearing = () => this.camera.bearing
  getCenterElevation = () => this.elevation
  getContainer = () => ({ clientWidth: WIDTH, clientHeight: HEIGHT })
  getCanvasContainer = () => this.canvas
  cameraForBounds = ([[west, south], [east, north]]: [LonLat, LonLat], { padding }: { padding: number }) => {
    const width = (mercatorX(east) - mercatorX(west)) * 512
    const height = (mercatorY(south) - mercatorY(north)) * 512
    return { zoom: Math.log2(Math.min((WIDTH - 2 * padding) / width, (HEIGHT - 2 * padding) / height)) }
  }
  /** Como MapLibre, avisa de que la cámara empieza a moverse, sin `originalEvent`: no la mueve la persona. */
  jumpTo = ({ elevation, padding, ...options }: Partial<MapCamera> & { elevation?: number; padding?: unknown }) => {
    for (const listener of this.moveStart) listener({})
    this.camera = { ...this.camera, ...options }
    if (elevation !== undefined) this.elevation = elevation
    if (padding !== undefined) this.padding = padding
    this.log.push({ time: this.frames.time, camera: this.camera, elevation: this.elevation })
  }
  stop = () => void this.stops++
  setSourceTileLodParams = (levels: number, ratio: number) => void this.lod.push([levels, ratio])
  on = (_: 'movestart', listener: (event: { originalEvent?: unknown }) => void) => void this.moveStart.add(listener)
  off = (_: 'movestart', listener: (event: { originalEvent?: unknown }) => void) => void this.moveStart.delete(listener)
  /** Otro movimiento de la cámara empieza (un `easeTo`, el ratón): con `originalEvent` si la mueve la persona. */
  startMoving(byUser: boolean) {
    for (const listener of this.moveStart) listener(byUser ? { originalEvent: new Event('click') } : {})
  }
}

/** La vista inicial de la app: la huella encuadrada con 24 px de margen, en vertical y al norte. */
function startCamera(map: FakeMap): MapCamera {
  const [sw, ne] = FOOTPRINT
  const fit = map.cameraForBounds([sw, ne], { padding: 24 })
  return { center: [(sw[0] + ne[0]) / 2, (sw[1] + ne[1]) / 2], zoom: fit.zoom, pitch: 0, bearing: 0 }
}

let frames: Frames
let map: FakeMap
let camera: ZoneCamera

beforeEach(() => {
  frames = new Frames()
  map = new FakeMap(frames, { center: [0, 0], zoom: 0, pitch: 0, bearing: 0 })
  map.camera = startCamera(map)
  camera = new ZoneCamera({ frames, reducedMotion: () => false })
  camera.attach(map, TILE_LOD)
})

/** Pasa fotogramas durante `ms`. */
function run(ms: number) {
  for (let i = Math.round(ms / FRAME_MS); i > 0; i--) frames.tick()
}

/** Pasa fotogramas hasta que la cámara llega (deja de volar) y dice cuánto ha tardado, en ms. */
function untilArrival(limitMs = 10_000): number {
  const start = frames.time
  while (camera.getState().motion === 'flying') {
    if (frames.time - start > limitMs) throw new Error('la cámara no llega')
    frames.tick()
  }
  return frames.time - start
}

describe('ir a una zona', () => {
  it('vuela hasta encuadrarla inclinada, con el centro en el suyo, y al llegar la orbita a 4° por segundo', () => {
    camera.goTo(WEST)
    expect(camera.getState()).toEqual({ zone: WEST, motion: 'flying' })
    untilArrival()
    expect(camera.getState()).toEqual({ zone: WEST, motion: 'orbiting' })
    const { center, pitch, zoom } = map.camera
    expect(center[0]).toBeCloseTo(WEST.center[0], 6)
    expect(center[1]).toBeCloseTo(WEST.center[1], 6)
    expect(pitch).toBe(ZONE_PITCH)
    // La caja de la zona con 30 px de margen dentro del área libre, y 0,15 niveles más lejos.
    const fit = map.cameraForBounds([WEST.box.slice(0, 2) as LonLat, WEST.box.slice(2) as LonLat], { padding: 30 })
    expect(zoom).toBeCloseTo(fit.zoom - 0.15, 6)
    const before = map.camera.bearing
    run(1000)
    expect(map.camera.bearing - before).toBeCloseTo(ORBIT_DEG_PER_S, 1)
    expect(map.camera.center).toEqual(center)
  })
})

/** Lo que se mueve la vista en cada fotograma, en px/s: el centro en px de pantalla, más el zoom (~500 px por nivel)
 *  y la inclinación (~8 px por grado). Y el giro, en °/s. De las cámaras puestas desde `from` (ms). */
function speeds(from: number) {
  const frames = map.log.filter((entry) => entry.time > from)
  return frames.slice(1).map(({ time, camera: b }, i) => {
    const { time: before, camera: a } = frames[i]!
    const dt = (time - before) / 1000
    const px = 512 * 2 ** ((a.zoom + b.zoom) / 2)
    const center = Math.hypot(
      (mercatorX(b.center[0]) - mercatorX(a.center[0])) * px,
      (mercatorY(b.center[1]) - mercatorY(a.center[1])) * px,
    )
    const view = Math.hypot(center, (b.zoom - a.zoom) * 500, (b.pitch - a.pitch) * 8)
    return { time: time - from, view: view / dt, center: center / dt, turn: (b.bearing - a.bearing) / dt }
  })
}

/** Una sola curva: arranca casi en 0, sube a un único máximo y frena casi hasta 0, sin tramos casi quietos. */
function expectOneCurve(view: number[]) {
  const peak = Math.max(...view)
  const top = view.indexOf(peak)
  const noise = peak * 1e-3
  view.slice(0, top).forEach((v, i) => expect(view[i + 1]!).toBeGreaterThanOrEqual(v - noise))
  view.slice(top).forEach((v, i) => i > 0 && expect(v).toBeLessThanOrEqual(view[top + i - 1]! + noise))
  expect(view[0]! / peak).toBeLessThan(0.02)
  expect(view.at(-1)! / peak).toBeLessThan(0.02)
  const middle = view.slice(Math.round(view.length * 0.1), Math.round(view.length * 0.9))
  expect(Math.min(...middle) / peak).toBeGreaterThan(0.1)
}

describe('el vuelo', () => {
  it('dura 5,5 s por diagonal de pantalla del camino, entre 1,6 y 3,6 s', () => {
    const diagonal = Math.hypot(2560, 1340)
    expect(flightMs(diagonal / 2, 2560, 1340)).toBeCloseTo(2750)
    expect(flightMs(diagonal / 10, 2560, 1340)).toBe(1600)
    expect(flightMs(diagonal, 2560, 1340)).toBe(3600)
  })

  it('de una zona a otra: una sola curva de velocidad, y el giro sigue a 4° por segundo todo el vuelo', () => {
    camera.goTo(WEST)
    untilArrival()
    run(2000)
    const from = frames.time
    camera.goTo(EAST)
    const ms = untilArrival()
    expect(ms).toBeGreaterThan(3000)
    // El tope, 3,6 s, y el fotograma en el que se ve que ha llegado.
    expect(ms).toBeLessThanOrEqual(3600 + FRAME_MS + 1e-6)
    const flight = speeds(from).filter((f) => f.time <= ms)
    expectOneCurve(flight.map((f) => f.view))
    for (const { turn } of flight) expect(turn).toBeCloseTo(ORBIT_DEG_PER_S, 6)
  })

  it('desde la vista inicial: una sola curva, y la órbita entra en el último 40 %, de 0 a 4° por segundo', () => {
    const from = frames.time
    camera.goTo(WEST)
    const ms = untilArrival()
    const flight = speeds(from).filter((f) => f.time <= ms)
    expectOneCurve(flight.map((f) => f.view))
    const turns = flight.map((f) => [f.time / ms, f.turn] as const)
    for (const [s, turn] of turns) if (s <= 0.6) expect(turn).toBe(0)
    const ending = turns.filter(([s]) => s > 0.6).map(([, turn]) => turn)
    ending.slice(1).forEach((turn, i) => expect(turn).toBeGreaterThanOrEqual(ending[i]!))
    expect(ending.at(-1)).toBeCloseTo(ORBIT_DEG_PER_S, 1)
  })

  it('dura lo mismo en cualquier pantalla: de una zona a otra, ~3,5 s a 2560 × 1340 y a 1600 × 900', () => {
    camera.goTo(WEST)
    untilArrival()
    camera.goTo(EAST)
    const wide = untilArrival()
    const small = new FakeMap(frames, map.camera)
    small.getContainer = () => ({ clientWidth: 1600, clientHeight: 900 })
    small.cameraForBounds = ([[west, south], [east, north]], { padding }) => ({
      zoom: Math.log2(
        Math.min(
          (1600 - 2 * padding) / ((mercatorX(east) - mercatorX(west)) * 512),
          (900 - 2 * padding) / ((mercatorY(south) - mercatorY(north)) * 512),
        ),
      ),
    })
    const other = new ZoneCamera({ frames, reducedMotion: () => false })
    other.attach(small, TILE_LOD)
    other.goTo(WEST)
    while (other.getState().motion === 'flying') frames.tick()
    other.goTo(EAST)
    const start = frames.time
    while (other.getState().motion === 'flying') frames.tick()
    expect(Math.abs(frames.time - start - wide)).toBeLessThan(200)
  })
})

describe('el detalle lejano', () => {
  it('durante el vuelo, el de por defecto de MapLibre; desde el 85 % del vuelo, el de siempre', () => {
    const from = frames.time
    camera.goTo(WEST)
    expect(map.lod).toEqual([FLIGHT_TILE_LOD])
    const ms = untilArrival()
    expect(map.lod).toEqual([FLIGHT_TILE_LOD, TILE_LOD])
    const sharp = map.log.findIndex((entry) => entry.time > from + 0.85 * ms)
    expect(map.log[sharp - 1]!.time - from).toBeLessThan(0.85 * ms)
    run(1000)
    expect(map.lod).toEqual([FLIGHT_TILE_LOD, TILE_LOD])
  })

  it('si el vuelo se corta, vuelve al de siempre', () => {
    camera.goTo(WEST)
    run(500)
    camera.stop()
    expect(map.lod).toEqual([FLIGHT_TILE_LOD, TILE_LOD])
  })
})

describe('parar', () => {
  it('«Detener» deja la cámara donde está, con la zona elegida', () => {
    camera.goTo(WEST)
    untilArrival()
    run(500)
    camera.stop()
    expect(camera.getState()).toEqual({ zone: WEST, motion: 'still' })
    const still = map.camera
    run(1000)
    expect(map.camera).toBe(still)
  })

  it('tocar el mapa (ratón, dedo, rueda o teclado) para el vuelo y la órbita', () => {
    for (const type of ['mousedown', 'touchstart', 'wheel', 'keydown']) {
      camera.goTo(WEST)
      run(300)
      map.canvas.dispatchEvent(new Event(type))
      expect(camera.getState().motion).toBe('still')
    }
  })

  it('cualquier otro movimiento la para: los controles, los botones 2D, 3D y «Encajar» o la presentación', () => {
    camera.goTo(WEST)
    untilArrival()
    run(500)
    // Sus propios movimientos, no.
    expect(camera.getState().motion).toBe('orbiting')
    map.startMoving(false)
    expect(camera.getState().motion).toBe('still')
    camera.goTo(EAST)
    run(300)
    map.startMoving(true)
    expect(camera.getState().motion).toBe('still')
  })

  it('«Orbitar» vuelve a girar alrededor del centro de la vista, entrando suave hasta 4° por segundo', () => {
    camera.goTo(WEST)
    untilArrival()
    camera.stop()
    const { center } = map.camera
    const from = frames.time
    camera.orbit()
    expect(camera.getState()).toEqual({ zone: WEST, motion: 'orbiting' })
    run(2000)
    const turns = speeds(from).map((f) => f.turn)
    turns.slice(1).forEach((turn, i) => expect(turn).toBeGreaterThanOrEqual(turns[i]! - 1e-9))
    expect(turns[0]).toBeLessThan(0.2)
    expect(turns.at(-1)).toBeCloseTo(ORBIT_DEG_PER_S, 6)
    expect(map.camera.center).toEqual(center)
  })
})

describe('⌂, la vista inicial', () => {
  it('vuela a ella sin orbitar y por el camino corto del rumbo, y deja de haber zona elegida', () => {
    camera.goTo(WEST)
    untilArrival()
    run(1000)
    map.camera = { ...map.camera, bearing: 170 }
    const from = frames.time
    camera.flyTo(startCamera(map))
    expect(camera.getState()).toEqual({ zone: null, motion: 'flying' })
    const ms = untilArrival()
    expect(camera.getState()).toEqual({ zone: null, motion: 'still' })
    expect(map.camera).toMatchObject({ pitch: 0, zoom: startCamera(map).zoom })
    expect(((map.camera.bearing % 360) + 360) % 360).toBeCloseTo(0, 6)
    const flight = speeds(from).filter((f) => f.time <= ms)
    expect(Math.max(...flight.map((f) => f.turn))).toBeLessThanOrEqual(0)
    expectOneCurve(flight.map((f) => f.view))
    run(1000)
    expect(((map.camera.bearing % 360) + 360) % 360).toBeCloseTo(0, 6)
  })
})

describe('con movimiento reducido', () => {
  it('va a la zona sin vuelo ni órbita, y «Orbitar» no gira', () => {
    const reduced = new ZoneCamera({ frames, reducedMotion: () => true })
    reduced.attach(map, TILE_LOD)
    reduced.goTo(WEST)
    expect(reduced.getState()).toEqual({ zone: WEST, motion: 'still' })
    expect(map.camera).toMatchObject({ center: WEST.center, pitch: ZONE_PITCH })
    expect(map.lod).toEqual([])
    const still = map.camera
    reduced.orbit()
    run(1000)
    expect(map.camera).toBe(still)
    expect(reduced.getState().motion).toBe('still')
  })
})

describe('el mapa, que llega después', () => {
  it('una zona pedida sin mapa vuela en cuanto lo hay', () => {
    const later = new ZoneCamera({ frames, reducedMotion: () => false })
    later.goTo(EAST)
    expect(later.getState()).toEqual({ zone: EAST, motion: 'flying' })
    later.attach(map, TILE_LOD)
    while (later.getState().motion === 'flying') frames.tick()
    expect(later.getState()).toEqual({ zone: EAST, motion: 'orbiting' })
    expect(map.camera.center[0]).toBeCloseTo(EAST.center[0], 6)
  })

  it('al soltar el mapa a medio vuelo, el vuelo vuelve a empezar con el siguiente', () => {
    const fresh = new ZoneCamera({ frames, reducedMotion: () => false })
    const detach = fresh.attach(map, TILE_LOD)
    fresh.goTo(EAST)
    run(300)
    detach()
    const moved = map.log.length
    run(500)
    expect(map.log.length).toBe(moved)
    fresh.attach(map, TILE_LOD)
    while (fresh.getState().motion === 'flying') frames.tick()
    expect(map.camera.center[1]).toBeCloseTo(EAST.center[1], 6)
  })
})

it('otra zona a medio vuelo sale desde donde está la cámara, sin saltos, y con el giro que ya llevaba', () => {
  camera.goTo(WEST)
  run(1500)
  const before = map.camera
  const [turning] = speeds(frames.time - 1.5 * FRAME_MS)
  expect(turning!.turn).toBeGreaterThan(0.5)
  const from = frames.time
  camera.goTo(EAST)
  frames.tick()
  const px = 512 * 2 ** before.zoom
  const jump = Math.hypot(
    (mercatorX(map.camera.center[0]) - mercatorX(before.center[0])) * px,
    (mercatorY(map.camera.center[1]) - mercatorY(before.center[1])) * px,
  )
  expect(jump).toBeLessThan(1)
  // El primer fotograma del vuelo nuevo: de la cámara de antes del clic a la siguiente.
  expect(speeds(from - FRAME_MS / 2)[0]!.turn).toBeCloseTo(turning!.turn, 6)
  untilArrival()
  expect(map.camera.center[0]).toBeCloseTo(EAST.center[0], 6)
})

describe('la zona en la que ya está', () => {
  it('volver a pulsar la que ya orbita no vuelve a volar: sigue girando a 4° por segundo', () => {
    camera.goTo(WEST)
    untilArrival()
    const lod = map.lod.length
    camera.goTo(WEST)
    expect(camera.getState()).toEqual({ zone: WEST, motion: 'orbiting' })
    expect(map.lod).toHaveLength(lod)
    const before = map.camera.bearing
    run(1000)
    expect(map.camera.bearing - before).toBeCloseTo(ORBIT_DEG_PER_S, 6)
  })

  it('pulsar la zona en la que está parada vuelve a orbitarla, sin volar', () => {
    camera.goTo(WEST)
    untilArrival()
    camera.stop()
    const { center } = map.camera
    camera.goTo(WEST)
    expect(camera.getState()).toEqual({ zone: WEST, motion: 'orbiting' })
    run(2000)
    expect(map.camera.center).toEqual(center)
    expect(speeds(frames.time - 1.5 * FRAME_MS).at(-1)!.turn).toBeCloseTo(ORBIT_DEG_PER_S, 6)
  })
})

it('al soltar el mapa con la cámara quieta u orbitando, no queda ninguna zona elegida', () => {
  const fresh = new ZoneCamera({ frames, reducedMotion: () => false })
  const detach = fresh.attach(map, TILE_LOD)
  fresh.goTo(WEST)
  while (fresh.getState().motion === 'flying') frames.tick()
  detach()
  expect(fresh.getState()).toEqual({ zone: null, motion: 'still' })
})

// --- El centro a la altura del relieve, lo enfocado a la vista y el giro más corto --------------------------------

/** Un suelo llano, a `height` m sin exagerar. */
const flat = (height: number) => () => height

describe('en 3D, el centro de la cámara a la altura del relieve', () => {
  it('el vuelo a una cámara inclinada acaba con el centro en el suelo de su destino, con la exageración del relieve', () => {
    map.camera = { center: [-4.6, 40.35], zoom: 13, pitch: 58, bearing: 10 }
    map.elevation = 300 * EXAGGERATION
    camera.flyTo({ center: [-4.55, 40.33], zoom: 14, pitch: 58, bearing: 40, ground: 1200 })
    untilArrival()
    expect(map.elevation).toBeCloseTo(1200 * EXAGGERATION, 6)
    // Por el camino, de una altura a la otra sin saltos.
    const heights = map.log.map((entry) => entry.elevation)
    heights.slice(1).forEach((h, i) => expect(h).toBeGreaterThanOrEqual(heights[i]! - 1e-6))
  })

  it('de 2D a 3D, el centro sube con el relieve: en cada fotograma, el suelo por la exageración de esa inclinación', () => {
    const fresh = new ZoneCamera({ frames, reducedMotion: () => false })
    fresh.attach(map, TILE_LOD, flat(800))
    const from = map.log.length
    fresh.flyTo({ center: map.camera.center, zoom: map.camera.zoom, pitch: 60, bearing: -15 })
    while (fresh.getState().motion === 'flying') frames.tick()
    const flight = map.log.slice(from)
    for (const { camera: c, elevation } of flight) expect(elevation).toBeCloseTo(800 * reliefExaggeration(c.pitch), 6)
    expect(flight.at(-1)!.elevation).toBeCloseTo(800 * EXAGGERATION, 6)
  })

  it('a 2D, el centro baja a 0 m a la vez que se aplana el relieve y, al llegar, avisa una vez', () => {
    map.camera = { ...map.camera, pitch: 60, bearing: 30 }
    map.elevation = 800 * EXAGGERATION
    let arrived = 0
    camera.flyTo({ ...map.camera, pitch: 0, bearing: 0 }, { onArrive: () => arrived++ })
    untilArrival()
    run(500)
    expect(arrived).toBe(1)
    expect(map.elevation).toBe(0)
    expect(map.camera.pitch).toBe(0)
  })

  it('la zona se orbita alrededor de su centro, a la altura del relieve de su centro', () => {
    const fresh = new ZoneCamera({ frames, reducedMotion: () => false })
    fresh.attach(map, TILE_LOD, ([lon]) => (lon === WEST.center[0] ? 650 : 100))
    fresh.goTo(WEST)
    while (fresh.getState().motion === 'flying') frames.tick()
    expect(map.elevation).toBeCloseTo(650 * EXAGGERATION, 6)
    const { elevation } = map
    run(1000)
    expect(map.elevation).toBe(elevation)
  })

  it('sin relieve, el centro se queda a 0 m', () => {
    camera.flyTo({ center: [-4.55, 40.33], zoom: 14, pitch: 58, bearing: 40 })
    untilArrival()
    expect(map.log.every((entry) => entry.elevation === 0)).toBe(true)
  })
})

describe('el giro más corto', () => {
  it('tras una órbita larga, a un rumbo de destino de más de una vuelta, gira como mucho 180°', () => {
    for (const [now, target] of [
      [170, 900],
      [-170, 175],
      [10, -350 + 720],
    ] as const) {
      map.camera = { ...map.camera, bearing: now }
      const from = map.log.length
      camera.flyTo({ ...map.camera, center: [-4.55, 40.33], bearing: target })
      untilArrival()
      const bearings = [now, ...map.log.slice(from).map((entry) => entry.camera.bearing)]
      const turned = bearings.slice(1).reduce((sum, b, i) => sum + Math.abs(b - bearings[i]!), 0)
      expect(turned).toBeLessThanOrEqual(180 + 1e-6)
      expect((((map.camera.bearing - target) % 360) + 360) % 360).toBeCloseTo(0, 6)
    }
  })
})

describe('al llegar a lo elegido, el centro se asienta en el relieve', () => {
  it('a la altura pedida en 0,4 s, sin mover nada más', () => {
    map.camera = { ...map.camera, pitch: 60 }
    map.elevation = 900
    const before = map.camera
    camera.settleTo(1200)
    run(200)
    expect(map.elevation).toBeGreaterThan(900)
    expect(map.elevation).toBeLessThan(1200)
    run(300)
    expect(map.elevation).toBe(1200)
    expect(map.camera).toEqual(before)
    expect(camera.getState().motion).toBe('still')
  })

  it('tocar el mapa lo para donde esté', () => {
    map.elevation = 900
    camera.settleTo(1200)
    run(100)
    map.canvas.dispatchEvent(new Event('mousedown'))
    const stopped = map.elevation
    run(500)
    expect(map.elevation).toBe(stopped)
  })
})

describe('al pararse, el centro pasa al relieve sin mover la cámara', () => {
  it('de una vez, con el centro, la altura y el zoom de `centerOnTerrain`; la inclinación y el rumbo, igual', () => {
    map.camera = { ...map.camera, pitch: 60, bearing: 30 }
    map.elevation = 2432
    camera.settle({ center: [-4.503, 40.302], zoom: 13.4, elevation: 1242 })
    expect(map.elevation).toBe(1242)
    expect(map.camera).toEqual({ center: [-4.503, 40.302], zoom: 13.4, pitch: 60, bearing: 30 })
    run(500)
    expect(map.log).toHaveLength(1)
    expect(camera.getState().motion).toBe('still')
  })

  it('en un vuelo, no: el vuelo acaba donde iba', () => {
    camera.flyTo({ ...map.camera, center: [-4.55, 40.33], pitch: 60 })
    run(100)
    const flying = map.log.length
    camera.settle({ center: [0, 0], zoom: 3, elevation: 99 })
    expect(map.log.length).toBe(flying)
    expect(map.elevation).not.toBe(99)
  })
})

describe('el margen de la interfaz', () => {
  const CHROME = { top: 96, right: 388, bottom: 76, left: 56 }
  const NONE = { top: 0, right: 0, bottom: 0, left: 0 }

  it('con la cámara de la presentación, sin margen; vuelve, poco a poco, con el primer vuelo', () => {
    camera.setPadding(CHROME)
    camera.holdPadding(NONE)
    expect(map.padding).toEqual(NONE)
    // Mientras, un cambio de la interfaz no lo pone.
    camera.setPadding({ ...CHROME, top: 120 })
    expect(map.padding).toEqual(NONE)
    camera.flyTo({ ...map.camera, center: [-4.55, 40.33] })
    run(300)
    const between = map.padding as typeof CHROME
    expect(between.right).toBeGreaterThan(0)
    expect(between.right).toBeLessThan(388)
    untilArrival()
    expect(map.padding).toEqual({ ...CHROME, top: 120 })
    camera.setPadding(CHROME)
    expect(map.padding).toEqual(CHROME)
  })

  it('si otro vuelo corta el primero, el margen sigue desde donde iba hasta el de la interfaz', () => {
    camera.setPadding(CHROME)
    camera.holdPadding(NONE)
    camera.flyTo({ ...map.camera, center: [-4.55, 40.33] })
    run(300)
    camera.flyTo({ ...map.camera, center: [-4.6, 40.3] })
    untilArrival()
    expect(map.padding).toEqual(CHROME)
    // Ya suelto: un cambio de la interfaz se pone al momento.
    camera.setPadding({ ...CHROME, left: 70 })
    expect(map.padding).toEqual({ ...CHROME, left: 70 })
  })

  it('se pone en la cámara sin parar la órbita', () => {
    camera.goTo(WEST)
    untilArrival()
    camera.setPadding({ top: 96, right: 388, bottom: 76, left: 56 })
    expect(map.padding).toEqual({ top: 96, right: 388, bottom: 76, left: 56 })
    expect(camera.getState().motion).toBe('orbiting')
  })
})

/** Una montaña: el suelo a `height` m en un círculo de `radiusM` alrededor de `at`, y a 0 m fuera. */
function hill(at: LonLat, radiusM: number, height: number) {
  return ([lon, lat]: LonLat) => {
    const dx = (lon - at[0]) * 111320 * Math.cos((lat * Math.PI) / 180)
    const dy = (lat - at[1]) * 111320
    return Math.hypot(dx, dy) <= radiusM ? height : 0
  }
}

/** El punto a `m` metros de `from` hacia el rumbo `deg`. */
function toward(from: LonLat, deg: number, m: number): LonLat {
  const rad = (deg * Math.PI) / 180
  return [
    from[0] + (Math.sin(rad) * m) / (111320 * Math.cos((from[1] * Math.PI) / 180)),
    from[1] + (Math.cos(rad) * m) / 111320,
  ]
}

describe('lo enfocado se ve: la línea de visión con el relieve', () => {
  const target: LonLat = [-4.5, 40.3]
  const screen = { height: 900, fovDeg: 36.87 }
  const view = { center: target, zoom: 14.3, pitch: 58, bearing: 100, ground: 0 }

  it('sin nada delante, se quedan el rumbo y la inclinación pedidos', () => {
    expect(clearView(target, view, screen, flat(0))).toEqual(view)
  })

  it('con una montaña entre la cámara y el objetivo, el primer rumbo libre de ±30°, ±60°… hasta 180°', () => {
    // La cámara mira al 100°, así que está al 280° del objetivo, a unos 3,4 km: la montaña, a 2 km por ese lado.
    const ground = hill(toward(target, 280, 2000), 800, 1500)
    expect(clearView(target, view, screen, ground)).toEqual({ ...view, bearing: 130 })
  })

  it('si la tapa por todos lados, menos inclinación; y si ni así, casi cenital', () => {
    // Un anillo de sierras entre 3 y 4 km: a 58° la cámara queda encima; a 48°, dentro del anillo.
    const ring = ([lon, lat]: LonLat) => {
      const d = Math.hypot((lon - target[0]) * 111320 * Math.cos((lat * Math.PI) / 180), (lat - target[1]) * 111320)
      return d >= 3000 && d <= 4000 ? 1000 : 0
    }
    expect(clearView(target, view, screen, ring)).toEqual({ ...view, pitch: 48 })
    expect(clearView(target, view, screen, (at) => (at === target ? 0 : 5000))).toEqual({ ...view, pitch: 20 })
  })
})

describe('el encuadre de un núcleo y de una carretera', () => {
  const settlement = {
    lonlat: [-4.6976, 40.316] as LonLat,
    front_lonlat: [-4.6876, 40.318] as LonLat,
    distance: { value: 880 },
    bearing_deg: 282,
    in_burned_area: false,
  }

  it('un núcleo en 3D, de cerca (z14,3) y con la cámara detrás, mirando hacia su punto del frente', () => {
    expect(settlementView(settlement, { pitch: 58, bearing: 0 })).toEqual({
      center: settlement.lonlat,
      zoom: 14.3,
      pitch: 58,
      bearing: 282 + 180,
    })
  })

  it('a más de 1,5 km del frente, 0,8 niveles más lejos cada vez que se duplica la distancia; dentro, sin girar', () => {
    expect(settlementView({ ...settlement, distance: { value: 6000 } }, { pitch: 58, bearing: 0 }).zoom).toBeCloseTo(
      14.3 - 1.6,
      6,
    )
    expect(
      settlementView({ ...settlement, in_burned_area: true, distance: { value: 0 } }, { pitch: 58, bearing: 33 }),
    ).toMatchObject({ zoom: 14.3, bearing: 33 })
  })

  it('en 2D, una caja con el núcleo en el centro y su punto del frente dentro, con un 30 % de margen y 350 m como poco', () => {
    const [[west, south], [east, north]] = settlementBox(settlement)
    expect((west + east) / 2).toBeCloseTo(settlement.lonlat[0], 9)
    expect((south + north) / 2).toBeCloseTo(settlement.lonlat[1], 9)
    expect(east - settlement.lonlat[0]).toBeCloseTo(0.01 * 1.3, 9)
    // De norte a sur, el frente está a 0,002°: manda el mínimo de 350 m.
    expect(north - settlement.lonlat[1]).toBeCloseTo(350 / 111320, 9)
  })

  it('una carretera en 3D, como mucho 2,5 km alrededor de su escudo; en 2D, entera', () => {
    const label: LonLat = [-4.5, 40.3]
    const points: LonLat[] = [
      [-4.6, 40.3],
      [-4.5, 40.3],
      [-4.48, 40.35],
    ]
    const [[w3, s3], [e3, n3]] = roadBox(label, points, true)
    const mLon = 111320 * Math.cos((40.3 * Math.PI) / 180)
    expect(e3 - label[0]).toBeCloseTo(2500 / mLon, 9)
    expect(label[0] - w3).toBeCloseTo(2500 / mLon, 9)
    expect(n3 - label[1]).toBeCloseTo(2500 / 111320, 9)
    expect(label[1] - s3).toBeCloseTo(2500 / 111320, 9)
    const [[w2], [, n2]] = roadBox(label, points, false)
    expect(label[0] - w2).toBeCloseTo(0.1, 9)
    expect(n2 - label[1]).toBeCloseTo(0.05, 9)
  })

  it('de cerca: hasta z14,6, y 0,3 niveles más cerca en 3D, que acorta lo que va hacia el horizonte', () => {
    expect(closeZoom(13, false)).toBe(13)
    expect(closeZoom(13, true)).toBeCloseTo(13.3, 9)
    expect(closeZoom(14.5, true)).toBe(14.6)
  })
})
