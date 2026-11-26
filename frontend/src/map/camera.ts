/** La cámara de las zonas del incendio: el vuelo a una zona o a la vista inicial, en un solo movimiento, y la
 *  órbita alrededor del centro de la zona. Como `vuela()` de la maqueta: un `jumpTo` en cada fotograma.
 *
 *  - **El vuelo es directo** (14 oct: subir antes a la vista vertical daba movimientos raros y
 *    poco naturales): sin pasar por la vertical ni volver al norte. El zoom y la inclinación cambian de forma gradual,
 *    y el centro avanza a velocidad de pantalla constante aunque cambie el zoom (van Wijk y Nuij, sin alejarse).
 *  - **El camino se recorre a velocidad de pantalla**: una tabla con la longitud de cada tramo tal como se ve y un solo
 *    suavizado sobre ella, el de mínimo tirón, que arranca y frena con aceleración 0 (15 oct: el vuelo de una zona a
 *    otra tenía que ser más suave).
 *  - **La órbita no se corta**: si la cámara ya giraba, sigue igual durante el vuelo; si no, entra al final. Al llegar
 *    sigue girando hasta que se toca el mapa o se para.
 *  - **Cede ante cualquier otro movimiento**: el ratón, el dedo, la rueda, el teclado, los controles de MapLibre, los
 *    botones 2D, 3D y «Encajar» o la cámara de la presentación. Su `jumpTo` de cada fotograma, como el de MapLibre,
 *    pararía cualquier otra animación; así nadie tiene que acordarse de pararla antes de mover la cámara.
 *  - **Durante el vuelo, el detalle lejano por defecto de MapLibre**, que pinta más deprisa: con el de siempre del
 *    mapa (`TILE_LOD`), moviendo la cámara a 2560×1340, se perdían fotogramas a saltos en una pantalla de 165 Hz.
 *  - **Una sola animación**: 2D | 3D, ⌂ y los vuelos a lo elegido van por aquí, y cada vuelo corta el que
 *    hubiera. Con dos a la vez, el vuelo a un núcleo aún en marcha devolvía la inclinación a 0 en cada fotograma.
 *  - **En 3D, el centro de la cámara va a la altura del relieve**: el suelo bajo él por la exageración de su
 *    inclinación (`reliefExaggeration`), también a medio vuelo. Con el centro a 0 m, de cerca la cámara quedaba dentro
 *    de las montañas (el relieve ×2,5 pasa de 3.000 m en La Mierla) y lo enfocado no era el centro de giro.
 *
 *  No importa nada en tiempo de ejecución: App la crea sin cargar el trozo del mapa. */
import type { NearbySettlement } from '@/api/types'

import type { MapCamera } from './cameraMessage'
import { fromMercator, type LonLat, toMercator } from './mercator'
import type { FireZone } from './zones'

/** La exageración del relieve, la de la presentación. */
export const EXAGGERATION = 2.5
/** La inclinación desde la que el relieve está entero: por debajo crece con ella, y en vertical es plano. */
const FULL_RELIEF_PITCH = 20

/** La exageración del relieve a una inclinación: 0 en vertical (el mapa plano de 2D), ×2,5 desde 20°, y entre medias
 *  una curva suave. Así el relieve crece al inclinar la cámara y se aplana al volver a 2D, la mueva quien la mueva. */
export function reliefExaggeration(pitch: number): number {
  const t = Math.min(1, Math.max(0, pitch / FULL_RELIEF_PITCH))
  return EXAGGERATION * t * t * (3 - 2 * t)
}

/** Grados por segundo de la órbita. */
export const ORBIT_DEG_PER_S = 4
/** La inclinación con la que se encuadra una zona. */
export const ZONE_PITCH = 62
/** Px de margen alrededor de lo que se encuadra, dentro del área libre (la que no tapa la interfaz). */
export const FRAME_PADDING_PX = 30
/** Los niveles de zoom que se aleja la cámara tras encuadrar una zona. */
const ZONE_ZOOM_OUT = 0.15
/** Cuánto «se ve» un nivel de zoom, un grado de inclinación y un grado de rumbo, en px de pantalla. */
const ZOOM_PX = 500
const PITCH_PX = 8
const BEARING_PX = 4
/** Lo que dura un vuelo: 5,5 s por diagonal de pantalla del camino, entre 1,6 y 3,6 s. Así dura lo mismo en cualquier
 *  pantalla: medido en px, en una de 2560 tocaba el tope. */
const MS_PER_DIAGONAL = 5500
const MIN_MS = 1600
const MAX_MS = 3600
/** El detalle lejano durante el vuelo (`setSourceTileLodParams`): el de por defecto de MapLibre (9,314 y 3). Desde el
 *  85 % del vuelo, ya despacio, el de siempre del mapa: lo lejano se afina en ~0,3 s, ya girando. */
export const FLIGHT_TILE_LOD: [number, number] = [9.314, 3]
const SHARP_FROM = 0.85
/** La órbita que no venía girando entra en el último 40 % del vuelo, de 0 a su velocidad. */
const ORBIT_FROM = 0.6
/** Ms en que la órbita retomada con «Orbitar» llega a su velocidad. */
const ORBIT_RAMP_MS = 800
/** Ms en que el centro se asienta en el relieve al llegar a lo elegido. */
const SETTLE_MS = 400
/** Lo más que cuenta un fotograma: tras una pausa (otra pestaña), la órbita no da un salto. */
const MAX_FRAME_S = 0.05
/** Tramos de la tabla del camino. */
const PATH_STEPS = 200
/** Px que mide el mundo a zoom 0 en MapLibre. */
const WORLD_PX = 512

/** El suavizado de mínimo tirón (10t³ − 15t⁴ + 6t⁵): una aceleración y una frenada, con aceleración 0 al principio y
 *  al final. Con el seno, la aceleración empezaba de golpe en su máximo. La velocidad máxima es 1,875 veces la media. */
function minimumJerk(t: number): number {
  return t * t * t * (t * (6 * t - 15) + 10)
}

const smoothstep = (t: number) => {
  const x = Math.min(1, Math.max(0, t))
  return x * x * (3 - 2 * x)
}

/** Una cámara a la que se vuela: la de MapLibre y, si se sabe, el suelo bajo su centro, sin exagerar (m). Sin él, el
 *  de la cámara (`ZoneCamera.attach`). */
export interface FlightCamera extends MapCamera {
  ground?: number
}

/** Una cámara de MapLibre con la altura de su centro (`elevation`, en m, ya exagerada). */
export type ElevatedCamera = MapCamera & { elevation: number }

/** El camino de un vuelo: la cámara en cada fracción de su longitud tal como se ve, y esa longitud en px. */
interface FlightPath {
  at(fraction: number): ElevatedCamera
  lengthPx: number
}

/** El giro más corto de un rumbo a otro, en grados: de −180 a 180. Tras una órbita, el rumbo de destino (mirar hacia
 *  el frente, ±180° si una montaña lo tapa) puede quedar a más de una vuelta del de ahora. */
export function shortestTurn(from: number, to: number): number {
  return ((((to - from) % 360) + 540) % 360) - 180
}

/** El camino de `from` a `to`. El zoom, la inclinación y el rumbo cambian de forma gradual con el parámetro u, y el
 *  centro avanza la fracción (r^u − 1) / (r − 1) del camino, con r el cociente de los anchos de la vista al final y
 *  al principio: así va a velocidad de pantalla constante aunque cambie el zoom. El rumbo va por el camino corto.
 *  El centro va a la altura del suelo, que pasa del de `from` (`ground0`) al de `to` (`ground1`), por la exageración
 *  del relieve a la inclinación de cada punto: al inclinar, sube con el relieve, y al volver a 2D baja a 0 m con él.
 *
 *  La longitud de cada tramo, tal como se ve, es la del centro en px de pantalla con la de un nivel de zoom (~500 px),
 *  un grado de inclinación (~8 px) y un grado de rumbo (~4 px): `at` reparte el camino por esa longitud. */
function flightPath(from: MapCamera, to: MapCamera, ground0: number, ground1: number): FlightPath {
  const [x0, y0] = toMercator(from.center)
  const [x1, y1] = toMercator(to.center)
  const r = 2 ** (from.zoom - to.zoom)
  const share = (u: number) => (Math.abs(r - 1) < 1e-6 ? u : (r ** u - 1) / (r - 1))
  const turn = shortestTurn(from.bearing, to.bearing)
  const pose = (u: number) => ({
    x: x0 + (x1 - x0) * share(u),
    y: y0 + (y1 - y0) * share(u),
    zoom: from.zoom + (to.zoom - from.zoom) * u,
    pitch: from.pitch + (to.pitch - from.pitch) * u,
    bearing: from.bearing + turn * u,
    ground: ground0 + (ground1 - ground0) * u,
  })
  const lengths = [0]
  for (let i = 1, a = pose(0); i <= PATH_STEPS; i++) {
    const b = pose(i / PATH_STEPS)
    const px = WORLD_PX * 2 ** ((a.zoom + b.zoom) / 2)
    const step = Math.hypot(
      (b.x - a.x) * px,
      (b.y - a.y) * px,
      (b.zoom - a.zoom) * ZOOM_PX,
      (b.pitch - a.pitch) * PITCH_PX,
      (b.bearing - a.bearing) * BEARING_PX,
    )
    lengths.push(lengths[i - 1]! + step)
    a = b
  }
  const total = lengths[PATH_STEPS]!
  /** El parámetro u en el que se lleva recorrida la fracción `e` de la longitud. */
  const parameter = (e: number) => {
    if (total < 1) return e
    const goal = e * total
    let low = 0
    let high = PATH_STEPS
    while (high - low > 1) {
      const middle = (low + high) >> 1
      if (lengths[middle]! < goal) low = middle
      else high = middle
    }
    const span = lengths[high]! - lengths[low]!
    return (low + (span > 0 ? (goal - lengths[low]!) / span : 0)) / PATH_STEPS
  }
  return {
    at(fraction) {
      const { x, y, zoom, pitch, bearing, ground } = pose(parameter(Math.min(1, Math.max(0, fraction))))
      return { center: fromMercator([x, y]), zoom, pitch, bearing, elevation: ground * reliefExaggeration(pitch) }
    },
    lengthPx: total,
  }
}

/** Lo que dura un vuelo de `lengthPx` en una vista de `width` × `height` px. */
export function flightMs(lengthPx: number, width: number, height: number): number {
  const diagonal = Math.hypot(width, height) || 1
  return Math.min(MAX_MS, Math.max(MIN_MS, (MS_PER_DIAGONAL * lengthPx) / diagonal))
}

// --- Lo enfocado, de cerca y a la vista -------------------------------------------------------------------

const M_PER_DEGREE = 111_320
/** El radio de la Tierra de MapLibre, en m. */
const EARTH_RADIUS_M = 6_371_008.8
/** Los rumbos que se prueban si una montaña tapa lo enfocado: el pedido y, a cada lado, de 30 en 30 hasta 180°. */
const TURNS = [0, 30, -30, 60, -60, 90, -90, 120, -120, 150, -150, 180]
/** Las inclinaciones que se prueban después, y la casi cenital si ninguna sirve. */
const LOWER_PITCHES = [48, 38]
const TOP_DOWN_PITCH = 20
/** Puntos de la línea de la cámara al objetivo que se miran, y lo que puede asomar el relieve por encima (m). */
const SIGHT_STEPS = 80
const SIGHT_MARGIN_M = 20

/** Lo que hace falta de la pantalla para saber dónde está la cámara: su alto en px y su campo de visión vertical. */
export interface Screen {
  height: number
  fovDeg: number
}

/** Una cámara desde la que se ve `target` en 3D: que la línea de la cámara al objetivo no pase por debajo del relieve.
 *  Prueba el rumbo de `camera` y, si una montaña lo tapa, rumbos a ±30°, ±60°… hasta 180°; si ninguno sirve, con menos
 *  inclinación (48° y 38°), y si no, casi cenital (20°). La cámara está a la distancia del centro de MapLibre para su
 *  zoom, por encima del centro, que va a la altura del suelo de `camera` (`ground`). Las alturas, con la exageración
 *  del relieve. Como `vistaSinTapar()` de la maqueta del cliente final (4.ª versión). */
export function clearView(
  target: LonLat,
  camera: FlightCamera,
  screen: Screen,
  ground: (at: LonLat) => number,
): FlightCamera {
  const [lon, lat] = target
  const cosLat = Math.cos((lat * Math.PI) / 180)
  const distancePx = (0.5 * screen.height) / Math.tan(((screen.fovDeg / 2) * Math.PI) / 180)
  const metersPerPx = (2 * Math.PI * EARTH_RADIUS_M * cosLat) / (512 * 2 ** camera.zoom)
  const distance = distancePx * metersPerPx
  const centerGround = camera.ground ?? ground(target)
  const clear = (bearing: number, pitch: number) => {
    const exaggeration = reliefExaggeration(pitch)
    const center = centerGround * exaggeration
    const goal = ground(target) * exaggeration
    const [p, b] = [(pitch * Math.PI) / 180, (bearing * Math.PI) / 180]
    const back = distance * Math.sin(p)
    const altitude = center + distance * Math.cos(p)
    const cx = lon - (Math.sin(b) * back) / (M_PER_DEGREE * cosLat)
    const cy = lat - (Math.cos(b) * back) / M_PER_DEGREE
    for (let i = 1; i < SIGHT_STEPS; i++) {
      const t = i / SIGHT_STEPS
      const line = altitude + (goal - altitude) * t
      if (ground([cx + (lon - cx) * t, cy + (lat - cy) * t]) * exaggeration > line + SIGHT_MARGIN_M) return false
    }
    return true
  }
  for (const pitch of [camera.pitch, ...LOWER_PITCHES]) {
    for (const turn of TURNS) if (clear(camera.bearing + turn, pitch)) return { ...camera, bearing: camera.bearing + turn, pitch }
  }
  return { ...camera, pitch: TOP_DOWN_PITCH }
}

/** Hasta esta distancia del frente activo, un núcleo se ve a `SETTLEMENT_ZOOM`; más lejos, se aleja lo justo. */
const SETTLEMENT_ZOOM = 14.3
const SETTLEMENT_NEAR_M = 1500
const SETTLEMENT_ZOOM_PER_DOUBLING = 0.8
/** En 2D, el margen alrededor del núcleo y su punto del frente, y lo menos que se ve a cada lado (m). */
const SETTLEMENT_MARGIN = 1.3
const SETTLEMENT_MIN_M = 350
/** En 3D, lo más que se ve alrededor del escudo de una carretera (m), y lo menos a cada lado (grados). */
const ROAD_MAX_M = 2500
const ROAD_MIN_DEG: LonLat = [0.004, 0.003]
/** Lo más cerca que va la cámara al enfocar algo: desde z14 la ortofoto es la del IGN a su resolución. */
const CLOSE_MAX_ZOOM = 14.6
/** En 3D, la vista inclinada acorta lo que va hacia el horizonte: niveles más cerca. */
const CLOSE_3D_ZOOM_IN = 0.3
/** El zoom máximo con el que se encuadra lo que se enfoca. */
export const FOCUS_FIT_MAX_ZOOM = 14.4

/** Lo que usa la cámara de un núcleo cercano. */
type Settlement = Pick<NearbySettlement, 'lonlat' | 'front_lonlat' | 'bearing_deg' | 'in_burned_area'> & {
  distance: { value: number }
}

/** Un núcleo en 3D: de cerca (z14,3, más lejos si está a más de 1,5 km del frente activo) y con la cámara detrás de él,
 *  mirando hacia su punto del frente, que se ve al fondo. Dentro del área quemada, con el rumbo de ahora (`bearing`). */
export function settlementView(settlement: Settlement, { pitch, bearing }: { pitch: number; bearing: number }): MapCamera {
  const far = Math.max(1, settlement.distance.value / SETTLEMENT_NEAR_M)
  return {
    center: settlement.lonlat,
    zoom: SETTLEMENT_ZOOM - SETTLEMENT_ZOOM_PER_DOUBLING * Math.log2(far),
    pitch,
    bearing: settlement.in_burned_area ? bearing : settlement.bearing_deg + 180,
  }
}

/** Un núcleo en 2D: la caja que lo deja en el centro de giro con su punto del frente a la vista, con un 30 % de margen
 *  y, como poco, 350 m a cada lado. */
export function settlementBox({ lonlat: [lon, lat], front_lonlat: [fLon, fLat] }: Settlement): [LonLat, LonLat] {
  const mLon = M_PER_DEGREE * Math.cos((lat * Math.PI) / 180)
  const dx = Math.max(Math.abs(fLon - lon) * SETTLEMENT_MARGIN, SETTLEMENT_MIN_M / mLon)
  const dy = Math.max(Math.abs(fLat - lat) * SETTLEMENT_MARGIN, SETTLEMENT_MIN_M / M_PER_DEGREE)
  return [
    [lon - dx, lat - dy],
    [lon + dx, lat + dy],
  ]
}

/** Una carretera: una caja simétrica alrededor de su escudo (`label`) con todos sus tramos afectados (`points`), que
 *  así queda en el centro de giro. En 3D, de cerca: como mucho 2,5 km a cada lado. */
export function roadBox([lon, lat]: LonLat, points: LonLat[], threeD: boolean): [LonLat, LonLat] {
  const mLon = M_PER_DEGREE * Math.cos((lat * Math.PI) / 180)
  const [maxLon, maxLat] = threeD ? [ROAD_MAX_M / mLon, ROAD_MAX_M / M_PER_DEGREE] : [Infinity, Infinity]
  const dx = Math.min(maxLon, Math.max(ROAD_MIN_DEG[0], ...points.map(([x]) => Math.abs(x - lon))))
  const dy = Math.min(maxLat, Math.max(ROAD_MIN_DEG[1], ...points.map(([, y]) => Math.abs(y - lat))))
  return [
    [lon - dx, lat - dy],
    [lon + dx, lat + dy],
  ]
}

/** El margen a la fracción `e` de `from` a `to`. */
function mixPadding(from: Padding, to: Padding, e: number): Padding {
  const mix = (a: number, b: number) => a + (b - a) * e
  return {
    top: mix(from.top, to.top),
    right: mix(from.right, to.right),
    bottom: mix(from.bottom, to.bottom),
    left: mix(from.left, to.left),
  }
}

/** El zoom de cerca de un encuadre: hasta z14,6 y, en 3D, 0,3 niveles más cerca. */
export function closeZoom(zoom: number, threeD: boolean): number {
  return Math.min(CLOSE_MAX_ZOOM, zoom + (threeD ? CLOSE_3D_ZOOM_IN : 0))
}

/** El margen de la cámara en px por cada lado: lo que tapa la interfaz (`padding` de MapLibre). */
export interface Padding {
  top: number
  right: number
  bottom: number
  left: number
}

/** Lo que usa la cámara del mapa de MapLibre. */
export interface CameraMap {
  getCenter(): { lng: number; lat: number }
  getZoom(): number
  getPitch(): number
  getBearing(): number
  /** La altura del centro de la cámara, en m (ya exagerada). Sin ella, 0 m. */
  getCenterElevation?(): number
  getContainer(): { clientWidth: number; clientHeight: number }
  /** Donde llegan el ratón, el dedo, la rueda y el teclado. */
  getCanvasContainer(): EventTarget
  cameraForBounds(bounds: [LonLat, LonLat], options: { padding: number }): { zoom?: number } | undefined
  jumpTo(camera: Partial<MapCamera> & { elevation?: number; padding?: Padding }): unknown
  /** Para una animación de MapLibre en marcha (un `easeTo` de los botones 2D y 3D). */
  stop(): unknown
  setSourceTileLodParams(maxZoomLevelsOnScreen: number, tileCountMaxMinRatio: number): unknown
  /** La cámara empieza a moverse: con cualquier `jumpTo`, `easeTo` o `flyTo`, y con el ratón o el dedo. */
  on(type: 'movestart', listener: () => void): unknown
  off(type: 'movestart', listener: () => void): unknown
}

/** Los fotogramas del navegador: cada uno llama con su hora. */
export interface Frames {
  request(callback: (now: number) => void): number
  cancel(id: number): void
}

const BROWSER_FRAMES: Frames = {
  request: (callback) => requestAnimationFrame(callback),
  cancel: (id) => cancelAnimationFrame(id),
}

const prefersReducedMotion = () =>
  typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches

/** Si la cámara vuela, orbita o está quieta. */
export type CameraMotion = 'flying' | 'orbiting' | 'still'

/** Lo que enseña el panel: la zona elegida (null tras ⌂ o al empezar) y qué hace la cámara. */
export interface ZoneCameraState {
  zone: FireZone | null
  motion: CameraMotion
}

/** Tocar el mapa (el ratón, el dedo, la rueda, el teclado) para la cámara antes de que se mueva: un clic, también. */
const TOUCHES = ['mousedown', 'touchstart', 'wheel', 'keydown'] as const

/** La cámara de las zonas de un análisis abierto: el panel la pide y el mapa, cuando está listo, la sigue. Una zona
 *  pedida antes de que haya mapa vuela en cuanto lo hay. */
export class ZoneCamera {
  private map: CameraMap | null = null
  private pending: FireZone | null = null
  private frame: number | null = null
  /** La hora del último fotograma de la animación. */
  private lastFrame: number | null = null
  /** A cuántos grados por segundo gira ahora la cámara. */
  private spin = 0
  /** El detalle lejano de siempre del mapa, que da al engancharse, y si ahora va el del vuelo. */
  private tileLod: [number, number] = FLIGHT_TILE_LOD
  private light = false
  /** Si el `jumpTo` en curso es suyo: su `movestart` no la para. */
  private moving = false
  private state: ZoneCameraState = { zone: null, motion: 'still' }
  /** El suelo bajo un punto, sin exagerar (m): del relieve, cuando lo hay; si no, 0. */
  private ground: (at: LonLat) => number = () => 0
  /** El margen de la interfaz, el que tiene ahora el mapa y si lo retiene la presentación (`holdPadding`). */
  private padding: Padding | null = null
  private applied: Padding | null = null
  private held = false
  private readonly listeners = new Set<() => void>()
  private readonly frames: Frames
  /** Si la persona pide menos movimiento (`prefers-reduced-motion`): la cámara salta y no orbita. */
  readonly reducedMotion: () => boolean

  constructor({ frames = BROWSER_FRAMES, reducedMotion = prefersReducedMotion } = {}) {
    this.frames = frames
    this.reducedMotion = reducedMotion
  }

  /** El mapa ya está listo: cargado, con su detalle lejano de siempre (`tileLod`) y sabiendo si hay relieve. Desde
   *  ahora lo mueve la cámara, que se para en cuanto lo toca o lo mueve otro. `ground`: el suelo bajo un punto, sin
   *  exagerar, al que va el centro en 3D (sin relieve, 0 m). Devuelve la función que lo suelta (al desmontarse el
   *  mapa). */
  attach(map: CameraMap, tileLod: [number, number], ground: (at: LonLat) => number = () => 0): () => void {
    this.map = map
    this.tileLod = tileLod
    this.ground = ground
    this.light = false
    const interrupted = () => {
      if (!this.moving && (this.state.motion !== 'still' || this.frame !== null)) this.stop()
    }
    const surface = map.getCanvasContainer()
    for (const type of TOUCHES) surface.addEventListener(type, interrupted, { passive: true })
    map.on('movestart', interrupted)
    const zone = this.pending
    this.pending = null
    if (zone) this.goTo(zone)
    return () => {
      for (const type of TOUCHES) surface.removeEventListener(type, interrupted)
      map.off('movestart', interrupted)
      // Un vuelo cortado al soltar el mapa vuelve a empezar con el siguiente (en desarrollo, React monta dos veces). Si
      // no volaba, sin mapa no queda zona elegida.
      const flying = this.state.motion === 'flying' ? this.state.zone : null
      this.map = null
      this.stop()
      this.pending = flying
      this.set(flying ? { zone: flying, motion: 'flying' } : { zone: null, motion: 'still' })
    }
  }

  /** Ir a una zona: vuela hasta encuadrarla inclinada a 62° y la orbita alrededor de su centro, que va a la altura
   *  de su relieve: con el margen de la interfaz, es el centro de giro. */
  goTo(zone: FireZone): void {
    const map = this.map
    if (!map) {
      this.pending = zone
      this.set({ zone, motion: 'flying' })
      return
    }
    const [west, south, east, north] = zone.box
    const fit = map.cameraForBounds(
      [
        [west, south],
        [east, north],
      ],
      { padding: FRAME_PADDING_PX },
    )
    const zoom = (fit?.zoom ?? map.getZoom()) - ZONE_ZOOM_OUT
    this.fly({ center: zone.center, zoom, pitch: ZONE_PITCH, bearing: map.getBearing() }, zone, null)
  }

  /** Vuela a una cámara sin orbitar: la de ⌂, 2D | 3D o lo elegido. `onArrive`, al llegar (no si se corta). Sin mapa
   *  enganchado aún, no hace nada y da false. */
  flyTo(camera: FlightCamera, { onArrive }: { onArrive?: () => void } = {}): boolean {
    if (!this.map) return false
    this.fly(camera, null, onArrive ?? null)
    return true
  }

  /** El centro de la cámara sobre el relieve sin mover la cámara: `anchor`, de `centerOnTerrain`, trae el
   *  centro, su altura y el zoom que dejan la vista igual. De una vez, porque no se ve: al pararse tras moverla a mano y
   *  al llegar a lo elegido. En un vuelo o una órbita, no. */
  settle(anchor: { center: LonLat; zoom: number; elevation: number }): void {
    if (!this.map || this.state.motion !== 'still') return
    this.cancel()
    this.jump(anchor)
  }

  /** El centro de la cámara a `elevation` (m) en 0,4 s, sin mover nada más: al llegar a lo elegido, a la altura del
   *  relieve ya pintado (`settleTarget`), para que quede en medio del área libre; es el final del vuelo. MapLibre 6.14
   *  no lleva `elevation` en `easeTo` con el centro sin pegar al suelo. Tocar el mapa lo para, como los vuelos. */
  settleTo(elevation: number): void {
    const map = this.map
    if (!map || this.state.motion !== 'still') return
    this.cancel()
    if (this.reducedMotion()) {
      this.jump({ elevation })
      return
    }
    const from = map.getCenterElevation?.() ?? 0
    const clock = this.clock(null)
    const step = (now: number) => {
      const s = Math.min(1, clock(now).elapsed / SETTLE_MS)
      this.jump({ elevation: from + (elevation - from) * smoothstep(s) })
      this.frame = s >= 1 ? null : this.frames.request(step)
    }
    this.frame = this.frames.request(step)
  }

  /** El margen de la interfaz (`Padding`): lo enfocado queda en medio del área libre y es el centro de giro. No para
   *  el vuelo ni la órbita, que siguen con él. Mientras lo retiene la presentación (`holdPadding`), se guarda para el
   *  primer vuelo. Sin mapa enganchado aún, no hace nada y da false. */
  setPadding(padding: Padding): boolean {
    if (!this.map) return false
    this.padding = padding
    if (!this.held) this.pad(padding)
    return true
  }

  /** Pone `padding` y lo retiene hasta que llega un vuelo, que pasa poco a poco al de la interfaz: la cámara que manda
   *  la presentación es la de MapLibre sin margen, y con él la perspectiva cambia y ya no cuadra. */
  holdPadding(padding: Padding): void {
    if (!this.map) return
    this.held = true
    this.pad(padding)
  }

  /** Para el vuelo o la órbita donde estén. La zona sigue elegida. */
  stop(): void {
    this.pending = null
    this.cancel()
    this.spin = 0
    this.lighten(false)
    if (this.state.motion !== 'still') this.set({ zone: this.state.zone, motion: 'still' })
  }

  /** Vuelve a orbitar alrededor del centro de la vista, entrando suave. Con movimiento reducido, nada. */
  orbit(): void {
    if (!this.map || this.reducedMotion() || this.state.motion !== 'still') return
    this.spinUp(this.state.zone)
  }

  /** Para `useSyncExternalStore`. */
  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener)
    return () => this.listeners.delete(listener)
  }

  getState = (): ZoneCameraState => this.state

  /** El vuelo a `to`: con `zone`, orbitándola; sin ella, al rumbo de `to`. `onArrive`, al llegar. */
  private fly(to: FlightCamera, zone: FireZone | null, onArrive: (() => void) | null): void {
    const map = this.map!
    const orbit = zone !== null
    const center = map.getCenter()
    const from: MapCamera = {
      center: [center.lng, center.lat],
      zoom: map.getZoom(),
      pitch: map.getPitch(),
      bearing: map.getBearing(),
    }
    // Con la órbita, el rumbo es suyo: el camino no lo cambia.
    const { ground: toGround, ...camera } = to
    const target: MapCamera = orbit ? { ...camera, bearing: from.bearing } : camera
    // El suelo de cada punta: el de destino, el que se sabe o el del relieve; el de salida, el que da la altura del centro
    // con la exageración de ahora (en 2D, plano, cualquiera).
    // Casi en vertical, la altura del centro dividida por una exageración casi nula daría un suelo de kilómetros: ahí,
    // el del relieve.
    const ground1 = toGround ?? this.ground(target.center)
    const exaggeration = reliefExaggeration(from.pitch)
    const ground0 =
      exaggeration >= EXAGGERATION / 2 ? (map.getCenterElevation?.() ?? 0) / exaggeration : this.ground(from.center)
    const path = flightPath(from, target, ground0, ground1)
    // El margen que retiene la presentación pasa con el vuelo al de la interfaz, el de ese momento; se suelta al llegar.
    const padFrom = this.held ? this.applied : null
    const padding = (e: number) => {
      if (!padFrom || !this.padding) return {}
      this.applied = mixPadding(padFrom, this.padding, e)
      if (e >= 1) this.held = false
      return { padding: this.applied }
    }
    // Ya está ahí: sin vuelo. La órbita sigue o, si estaba quieta, vuelve a empezar.
    if (path.lengthPx < 1) {
      if (padFrom) this.jump(padding(1))
      if (orbit && this.state.motion === 'orbiting') this.set({ zone, motion: 'orbiting' })
      else if (orbit && !this.reducedMotion()) this.spinUp(zone)
      else {
        this.stop()
        this.set({ zone, motion: 'still' })
        onArrive?.()
      }
      return
    }
    const running = this.frame !== null
    const spinAtStart = running ? this.spin : 0
    this.cancel()
    map.stop()
    if (this.reducedMotion()) {
      this.spin = 0
      this.jump({ ...target, elevation: ground1 * reliefExaggeration(target.pitch), ...padding(1) })
      this.set({ zone, motion: 'still' })
      onArrive?.()
      return
    }
    const { clientWidth, clientHeight } = map.getContainer()
    const ms = flightMs(path.lengthPx, clientWidth, clientHeight)
    this.lighten(true)
    this.set({ zone, motion: 'flying' })
    const clock = this.clock(running ? this.lastFrame : null)
    let turned = 0
    let arrived = false
    const step = (now: number) => {
      const { elapsed, dt } = clock(now)
      const s = Math.min(1, elapsed / ms)
      if (s >= SHARP_FROM) this.lighten(false)
      this.spin = !orbit
        ? 0
        : arrived
          ? ORBIT_DEG_PER_S
          : spinAtStart + (ORBIT_DEG_PER_S - spinAtStart) * smoothstep((s - ORBIT_FROM) / (1 - ORBIT_FROM))
      turned += this.spin * dt
      const camera = { ...path.at(minimumJerk(s)), ...padding(minimumJerk(s)) }
      this.jump(orbit ? { ...camera, bearing: from.bearing + turned } : camera)
      if (s >= 1 && !arrived) {
        arrived = true
        this.set({ zone, motion: orbit ? 'orbiting' : 'still' })
      }
      this.frame = s >= 1 && !orbit ? null : this.frames.request(step)
      if (s >= 1 && !orbit) onArrive?.()
    }
    this.frame = this.frames.request(step)
  }

  /** La órbita alrededor del centro de la vista, que entra de 0 a su velocidad en `ORBIT_RAMP_MS`. */
  private spinUp(zone: FireZone | null): void {
    const map = this.map!
    this.cancel()
    map.stop()
    this.set({ zone, motion: 'orbiting' })
    const clock = this.clock(null)
    const step = (now: number) => {
      const { elapsed, dt } = clock(now)
      this.spin = ORBIT_DEG_PER_S * Math.min(1, elapsed / ORBIT_RAMP_MS)
      this.jump({ bearing: map.getBearing() + this.spin * dt })
      this.frame = this.frames.request(step)
    }
    this.frame = this.frames.request(step)
  }

  /** Pone el margen en el mapa, ya. */
  private pad(padding: Padding): void {
    this.applied = padding
    this.jump({ padding })
  }

  /** Su `jumpTo`: el `movestart` que lanza MapLibre dentro no la para. */
  private jump(camera: Partial<MapCamera> & { elevation?: number; padding?: Padding }): void {
    this.moving = true
    try {
      this.map!.jumpTo(camera)
    } finally {
      this.moving = false
    }
  }

  /** Corta la animación en marcha, si la hay. */
  private cancel(): void {
    if (this.frame !== null) this.frames.cancel(this.frame)
    this.frame = null
  }

  /** El reloj de una animación, solo con la hora de los fotogramas: lo que lleva desde su primer fotograma (ms) y lo
   *  que ha pasado desde el anterior (s). En Chrome, lo que pide un clic corre en el mismo fotograma, con una hora
   *  anterior al clic: contado desde el clic, ese fotograma no giraba. `last` es el último fotograma de la animación
   *  que sustituye, si seguía: así el giro no pierde ninguno. */
  private clock(last: number | null): (now: number) => { elapsed: number; dt: number } {
    let start: number | null = null
    return (now) => {
      start ??= now
      const dt = last === null ? 0 : Math.min(MAX_FRAME_S, Math.max(0, now - last) / 1000)
      last = now
      this.lastFrame = now
      return { elapsed: now - start, dt }
    }
  }

  /** El detalle lejano del vuelo (`on`) o el de siempre. */
  private lighten(on: boolean): void {
    if (!this.map || on === this.light) return
    this.light = on
    this.map.setSourceTileLodParams(...(on ? FLIGHT_TILE_LOD : this.tileLod))
  }

  private set(state: ZoneCameraState): void {
    this.state = state
    for (const listener of this.listeners) listener()
  }
}
