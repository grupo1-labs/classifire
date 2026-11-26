import { mercX, mercY } from './projection'
import { bilinear, fieldOf, gridBox, type RGB, type WindField, type WindGrid, type WindStyle } from './wind'

// Las partículas de una capa del viento, sin WebGL: nacen en lo que se ve, se mueven con el viento de su punto y
// dejan una estela; renacen al salir de la pantalla, al acabar su vida o al alejar el zoom. Van por tiempo, no por
// fotograma: igual a 60 que a 165 Hz. Cada fotograma mueve un bloque de ellas. Su estela y su estado viven en
// `points` y `states`, que son también lo que dibuja la GPU.

/** Ms de un fotograma a 60 Hz: la unidad de tiempo del movimiento. */
const FRAME_MS = 1000 / 60
/** Los puntos de la estela, uno cada 1/30 s (2 fotogramas de 1/60 s): ~1 s. */
export const TRAIL_POINTS = 30
const RECORD_EVERY = 2
/** Como mucho, las que renacen en un fotograma; las demás, en los siguientes. Renacer cuesta (el rayo de la cámara al
 *  relieve) y, al girar, muchas salen de la pantalla a la vez: renacer todas costaba varios ms en ese fotograma. */
export const REBIRTHS_PER_FRAME = 150
/** Intentos de nacer en lo que se ve y dentro de la malla del viento. */
const SPAWN_TRIES = 12
/** La vida de una partícula, en fotogramas de 1/60 s: de 1 a 3,3 s, al azar. */
const MIN_LIFE = 60
const EXTRA_LIFE = 140
/** Fotogramas de 1/60 s en los que aparece y en los que se va. */
const FADE = 12
/** Como mucho, en tantos bloques: a 240 Hz, cada partícula se mueve uno de cada cuatro fotogramas. */
const MAX_BLOCKS = 4
/** Ms sin moverse (la capa apagada, la pestaña en segundo plano) tras los que empiezan de cero. */
const STALE_MS = 500
/** Los puntos de cada partícula en `points` (x, y y z, relativos a `origin`): el anillo de su estela, en el orden en
 *  que se escriben, y una copia del primero. Cada punto nuevo escribe solo el suyo. La copia está porque cada tramo
 *  se dibuja con dos puntos seguidos del búfer: así el que cierra el anillo, del último hueco al primero, también. */
export const SLOTS = TRAIL_POINTS + 1
/** Dónde va cada dato de una partícula en `states`, en floats: su color (r, g, b) y su opacidad; los puntos de su
 *  estela y dónde va el siguiente en el anillo; su último punto (x, y, z) y dónde está ahora (x, y, z). Con eso, el
 *  shader sabe el orden de cada punto y dibuja el último tramo hasta la partícula. */
export const STATE = { color: 0, alpha: 3, filled: 4, next: 5, last: 6, head: 9 } as const
export const STATE_FLOATS = 12

/** Lo que mueve las partículas en un fotograma: lo da la capa, con la cámara y el relieve de ese momento. */
export interface ParticleFrame {
  /** Ms, de `performance.now()`. */
  now: number
  /** El zoom del mapa. */
  zoom: number
  /** Las partículas en uso, por el tamaño del mapa (`particleCount`). */
  count: number
  /** El viento de la hora. */
  wind: WindGrid
  /** Grados de longitud por píxel de la pantalla, a la distancia de las partículas. */
  degreesPerPixel: number
  /** De Mercator a clip (4 × 4, por columnas): lo que se ve. */
  matrix: ArrayLike<number>
  /** Un punto al azar de lo que se ve, [lon, lat]; null si no lo encuentra. */
  spawn(): [number, number] | null
  /** La altura de una partícula en (x, y) de Mercator, en unidades de Mercator. */
  altitude(x: number, y: number, lat: number): number
}

/** Las partículas cuyos datos de la GPU han cambiado en un fotograma, de `first` a `end` (sin incluir). */
export interface ChangedRange {
  first: number
  end: number
}

export class Particles {
  /** Los puntos de las estelas: `SLOTS` puntos por partícula y uno más al final, que no se dibuja, para que el último
   *  tramo de la última partícula lea dentro del búfer. */
  readonly points: Float32Array
  /** Lo de cada partícula: `STATE_FLOATS` por partícula, en el orden de `STATE`. */
  readonly states: Float32Array
  /** El punto de Mercator al que van relativas las posiciones de la GPU: el centro de la malla del viento. Así caben
   *  en Float32 sin temblar en el zoom más cercano. */
  origin: [number, number] = [0, 0]

  private readonly style: WindStyle
  private readonly random: () => number
  /** Donde está cada una; NaN, sin nacer o muerta. */
  private readonly lon: Float64Array
  private readonly lat: Float64Array
  /** Fotogramas de 1/60 s desde el último punto de la estela. */
  private readonly sinceRecord: Float32Array
  /** Su edad y su vida, en fotogramas de 1/60 s. */
  private readonly age: Float32Array
  private readonly life: Float32Array
  private readonly uv = [0, 0]
  /** El viento de la hora: con otro, empiezan de cero. */
  private wind: WindGrid | null = null
  /** Si tiene que subirse todo a la GPU: al empezar de cero. */
  private everything = true
  /** Ms de un fotograma, suavizado: de él sale en cuántos bloques se mueven. */
  private frameMs = FRAME_MS
  private lastNow: number | undefined
  private turn = 0
  /** Cuándo se movió cada bloque, y con qué zoom. */
  private blockTime: number[] = []
  private blockZoom: number[] = []
  /** Las que aún pueden renacer en este fotograma. */
  private budget = 0

  constructor(style: WindStyle, random: () => number = Math.random) {
    const n = style.maxParticles
    this.style = style
    this.random = random
    this.points = new Float32Array((n * SLOTS + 1) * 3)
    this.states = new Float32Array(n * STATE_FLOATS)
    this.lon = new Float64Array(n).fill(NaN)
    this.lat = new Float64Array(n).fill(NaN)
    this.sinceRecord = new Float32Array(n)
    this.age = new Float32Array(n)
    this.life = new Float32Array(n)
  }

  /** Mueve un bloque de partículas: todas a 60 Hz o menos; a más, la parte que toca, cada una con el tiempo que ha
   *  pasado desde la última vez. Da las que han cambiado en la GPU. */
  step(frame: ParticleFrame): ChangedRange {
    const { lon, lat, uv, age, life, states, style } = this
    if (!this.sameWind(frame.wind) || (this.lastNow !== undefined && frame.now - this.lastNow > STALE_MS))
      this.reset(frame.wind)
    if (this.lastNow !== undefined) this.frameMs = this.frameMs * 0.9 + Math.min(50, frame.now - this.lastNow) * 0.1
    this.lastNow = frame.now
    const count = Math.min(frame.count, style.maxParticles)
    const blocks = Math.max(1, Math.min(MAX_BLOCKS, Math.round(FRAME_MS / this.frameMs)))
    const block = this.turn++ % blocks
    const first = Math.floor((block * count) / blocks)
    const end = Math.floor(((block + 1) * count) / blocks)
    const dt = Math.min(3, (frame.now - (this.blockTime[block] ?? frame.now - FRAME_MS)) / FRAME_MS)
    this.blockTime[block] = frame.now
    // Al alejar el zoom, la vista abarca 4 veces más por nivel: renace esa parte, para repartirlas por toda ella
    const lastZoom = this.blockZoom[block]
    const zoomedOut = lastZoom !== undefined && frame.zoom < lastZoom ? 1 - 4 ** (frame.zoom - lastZoom) : 0
    this.blockZoom[block] = frame.zoom
    const field = fieldOf(frame.wind, style.level)
    /** Grados que avanza por cada km/h en este paso. */
    const perKmh = style.speed * frame.degreesPerPixel * dt
    const m = frame.matrix
    this.budget = REBIRTHS_PER_FRAME
    for (let i = first; i < end; i++) {
      if (
        !bilinear(frame.wind, field, lon[i]!, lat[i]!, uv) ||
        (age[i]! += dt) > life[i]! ||
        this.random() < zoomedOut
      ) {
        this.rebirth(i, frame, field)
        continue
      }
      lon[i]! += uv[0]! * perKmh
      lat[i]! += uv[1]! * perKmh * Math.cos((lat[i]! * Math.PI) / 180)
      const x = mercX(lon[i]!)
      const y = mercY(lat[i]!)
      const z = frame.altitude(x, y, lat[i]!)
      // Fuera de la pantalla, con un margen del 10 %: renace dentro
      const w = m[3]! * x + m[7]! * y + m[11]! * z + m[15]!
      const sx = m[0]! * x + m[4]! * y + m[8]! * z + m[12]!
      const sy = m[1]! * x + m[5]! * y + m[9]! * z + m[13]!
      if (w <= 0 || Math.abs(sx) > 1.1 * w || Math.abs(sy) > 1.1 * w) {
        this.rebirth(i, frame, field)
        continue
      }
      this.sinceRecord[i]! += dt
      if (states[i * STATE_FLOATS + STATE.filled] === 0 || this.sinceRecord[i]! >= RECORD_EVERY) {
        this.record(i, x, y, z)
        this.sinceRecord[i]! %= RECORD_EVERY
      }
      const speed = Math.hypot(uv[0]!, uv[1]!)
      const alpha = style.opacity(speed) * Math.max(0, Math.min(1, age[i]! / FADE, (life[i]! - age[i]!) / FADE))
      this.draw(i, x, y, z, style.color(speed), alpha)
    }
    if (!this.everything) return { first, end }
    this.everything = false
    return { first: 0, end: style.maxParticles }
  }

  /** Dónde está una partícula, [lon, lat]; null si no ha nacido. */
  position(i: number): [number, number] | null {
    return Number.isNaN(this.lon[i]) ? null : [this.lon[i]!, this.lat[i]!]
  }

  /** La estela de una partícula, del punto más viejo al más nuevo: [x, y, z] en Mercator. La lee de lo que dibuja la
   *  GPU, en el orden que saca el shader: el punto `j` está en el hueco (siguiente − puntos + j) del anillo. */
  trail(i: number): [number, number, number][] {
    const [ox, oy] = this.origin
    const o = i * STATE_FLOATS
    const [n, next] = [this.states[o + STATE.filled]!, this.states[o + STATE.next]!]
    return Array.from({ length: n }, (_, j) => {
      const p = (i * SLOTS + ((next - n + j + TRAIL_POINTS) % TRAIL_POINTS)) * 3
      return [this.points[p]! + ox, this.points[p + 1]! + oy, this.points[p + 2]!]
    })
  }

  /** Si es el viento de antes: los mismos nodos y el mismo campo, aunque llegue en otro objeto. */
  private sameWind(wind: WindGrid): boolean {
    const before = this.wind
    const { level } = this.style
    return !!before && wind.lats === before.lats && wind.lons === before.lons && fieldOf(wind, level) === fieldOf(before, level)
  }

  /** Empiezan de cero con otro viento. */
  private reset(wind: WindGrid): void {
    this.wind = wind
    const [west, south, east, north] = gridBox(wind)
    this.origin = [(mercX(west) + mercX(east)) / 2, (mercY(north) + mercY(south)) / 2]
    this.lon.fill(NaN)
    this.states.fill(0)
    this.everything = true
    this.blockTime = []
    this.blockZoom = []
  }

  /** Añade un punto a la estela; el del primer hueco del anillo, también en su copia. */
  private record(i: number, x: number, y: number, z: number): void {
    const o = i * STATE_FLOATS
    const slot = this.states[o + STATE.next]!
    const write = (p: number) => {
      this.points[p] = x - this.origin[0]
      this.points[p + 1] = y - this.origin[1]
      this.points[p + 2] = z
    }
    write((i * SLOTS + slot) * 3)
    if (slot === 0) write((i * SLOTS + TRAIL_POINTS) * 3)
    this.states[o + STATE.next] = (slot + 1) % TRAIL_POINTS
    this.states[o + STATE.filled] = Math.min(this.states[o + STATE.filled]! + 1, TRAIL_POINTS)
  }

  /** Lo de la partícula para la GPU: su color y su opacidad de ahora, su último punto y dónde está. */
  private draw(i: number, x: number, y: number, z: number, rgb: RGB, alpha: number): void {
    const s = this.states
    const o = i * STATE_FLOATS
    const last = (i * SLOTS + ((s[o + STATE.next]! + TRAIL_POINTS - 1) % TRAIL_POINTS)) * 3
    s[o + STATE.color] = rgb[0] / 255
    s[o + STATE.color + 1] = rgb[1] / 255
    s[o + STATE.color + 2] = rgb[2] / 255
    s[o + STATE.alpha] = alpha
    s[o + STATE.last] = this.points[last]!
    s[o + STATE.last + 1] = this.points[last + 1]!
    s[o + STATE.last + 2] = this.points[last + 2]!
    s[o + STATE.head] = x - this.origin[0]
    s[o + STATE.head + 1] = y - this.origin[1]
    s[o + STATE.head + 2] = z
  }

  /** Muere (sin estela: la GPU no la dibuja) y renace en lo que se ve y dentro de la malla del viento, si quedan
   *  nacimientos en este fotograma; si no, espera al siguiente. */
  private rebirth(i: number, frame: ParticleFrame, field: WindField): void {
    this.lon[i] = NaN
    this.states[i * STATE_FLOATS + STATE.filled] = 0
    this.sinceRecord[i] = 0
    if (this.budget-- <= 0) return
    for (let k = 0; k < SPAWN_TRIES; k++) {
      const at = frame.spawn()
      if (at && bilinear(frame.wind, field, at[0], at[1], this.uv)) {
        this.lon[i] = at[0]
        this.lat[i] = at[1]
        this.age[i] = 0
        this.life[i] = MIN_LIFE + this.random() * EXTRA_LIFE
        return
      }
    }
  }
}
