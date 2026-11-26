import { MathUtils, Vector3, type PerspectiveCamera, type Vector3Tuple } from 'three'

/** Un encuadre, como una cámara de Blender: dónde está, a qué mira y la focal en mm. */
export interface Framing {
  position: Vector3 | Vector3Tuple
  target: Vector3 | Vector3Tuple
  /** Focal en mm, con el sensor de 36 mm de construir.py. */
  lens: number
  /** Lo que queda arriba en el encuadre. Sin él, lo decide `upFor`. */
  up?: Vector3 | Vector3Tuple
  /**
   * Dónde cae en la pantalla lo que mira la cámara, el centro de la perspectiva (x, y de 0 a 1 desde arriba a la
   * izquierda), como el desplazamiento de objetivo de Blender. Sin él, en el medio. Lo usa la transición a la vista 3D
   * de la app, cuya perspectiva va centrada en su mapa (ver `mapFraming`).
   */
  center?: readonly [x: number, y: number]
}

/**
 * Un encuadre fijo, o uno que cambia con el fotograma (un movimiento de cámara) y con los segundos
 * del reloj de ambiente (una deriva lenta mientras se habla).
 */
export type FramingAt = Framing | ((frame: number, time: number) => Framing)

export function framingAt(framing: FramingAt, frame: number, time: number): Framing {
  return typeof framing === 'function' ? framing(frame, time) : framing
}

export function toVector(v: Vector3 | Vector3Tuple): Vector3 {
  return Array.isArray(v) ? new Vector3(...v) : v.clone()
}

/**
 * El campo de visión vertical de three.js para una focal de Blender. Blender ajusta el sensor
 * de 36 mm al lado mayor del encuadre (sensor_fit AUTO).
 */
export function lensToFov(lens: number, aspect: number): number {
  const tanHalfLong = 18 / lens
  const tanHalfVertical = aspect >= 1 ? tanHalfLong / aspect : tanHalfLong
  return MathUtils.radToDeg(2 * Math.atan(tanHalfVertical))
}

const ZENITH = new Vector3(0, 0, 1)
const NORTH = new Vector3(0, 1, 0)

/**
 * Lo que queda arriba en el encuadre: el cenit, salvo cuando la cámara mira casi en vertical (más
 * de 64° hacia abajo); entonces, poco a poco, el norte, como en un mapa (orientar() de construir.py).
 * Antes de eso, una cámara oblicua que gira mantiene el horizonte derecho.
 */
export function upFor(position: Vector3, target: Vector3): Vector3 {
  const forward = target.clone().sub(position).normalize()
  const vertical = MathUtils.clamp((-forward.z - 0.9) / 0.09, 0, 1)
  return ZENITH.clone().lerp(NORTH, vertical).normalize()
}

/** El centro de la perspectiva cuando el encuadre no dice otro: el medio de la pantalla. */
export const MIDDLE = [0.5, 0.5] as const

/**
 * Pone el centro de la perspectiva de `camera` en `center` (ver `Framing.center`): la imagen se desplaza sin cambiar de
 * escala ni de FOV, como con el desplazamiento de objetivo. Va por la vista desplazada de three.js, en proporciones de
 * la pantalla: aguanta un cambio de tamaño de la ventana (`setViewOffset` pone el ancho/alto de la cámara con el de la
 * vista entera, que aquí es el suyo).
 */
export function applyCenter(camera: PerspectiveCamera, center: readonly [number, number] | undefined) {
  const [x, y] = center ?? MIDDLE
  const { aspect } = camera
  if (x === MIDDLE[0] && y === MIDDLE[1]) camera.clearViewOffset()
  else camera.setViewOffset(aspect, 1, (MIDDLE[0] - x) * aspect, MIDDLE[1] - y, aspect, 1)
}
