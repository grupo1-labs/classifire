// El viento de la hora de la imagen: la malla de `viento.json` y lo que se lee de ella. A 10 m (ECMWF
// IFS 9 km de Open-Meteo, el que usa la propagación) empuja el fuego; a ~1.500 m (850 hPa), lleva el humo.

import type { LonLatBox } from '../mercator'

/** Un campo de viento en km/h, hacia donde sopla: u hacia el este y v hacia el norte, un valor por nodo, fila a fila de
 *  sur a norte y, en cada fila, de oeste a este. */
export interface WindField {
  u: ArrayLike<number>
  v: ArrayLike<number>
}

/** La malla del viento de una hora (`viento.json`): sus nodos, de sur a norte y de oeste a este, cada `paso` grados; el
 *  viento a 10 m (`suelo`) y a 850 hPa (`alto`). */
export interface WindGrid {
  lats: ArrayLike<number>
  lons: ArrayLike<number>
  paso: number
  suelo: WindField
  alto: WindField
}

/** La caja de la malla: sus nodos de las esquinas, [oeste, sur, este, norte]. */
export const gridBox = ({ lons, lats }: WindGrid): LonLatBox => [
  lons[0]!,
  lats[0]!,
  lons[lons.length - 1]!,
  lats[lats.length - 1]!,
]

/** El viento en un punto, interpolado entre los cuatro nodos de alrededor: escribe u y v (km/h) en `out`. Falso, y
 *  `out` sin tocar, fuera de la malla. Sin crear nada: va en el bucle de cada partícula. */
export function bilinear(grid: WindGrid, field: WindField, lon: number, lat: number, out: number[]): boolean {
  const nx = grid.lons.length
  const ny = grid.lats.length
  const fx = (lon - grid.lons[0]!) / grid.paso
  const fy = (lat - grid.lats[0]!) / grid.paso
  if (!(fx >= 0 && fy >= 0 && fx <= nx - 1 && fy <= ny - 1)) return false
  const x0 = Math.floor(fx)
  const y0 = Math.floor(fy)
  const x1 = Math.min(x0 + 1, nx - 1)
  const y1 = Math.min(y0 + 1, ny - 1)
  const tx = fx - x0
  const ty = fy - y0
  const i00 = y0 * nx + x0
  const i01 = y0 * nx + x1
  const i10 = y1 * nx + x0
  const i11 = y1 * nx + x1
  const w00 = (1 - tx) * (1 - ty)
  const w01 = tx * (1 - ty)
  const w10 = (1 - tx) * ty
  const w11 = tx * ty
  const { u, v } = field
  out[0] = u[i00]! * w00 + u[i01]! * w01 + u[i10]! * w10 + u[i11]! * w11
  out[1] = v[i00]! * w00 + v[i01]! * w01 + v[i10]! * w10 + v[i11]! * w11
  return true
}

/** Las dos alturas del viento: a 10 m, la que empuja el fuego, y a ~1.500 m (850 hPa), la que lleva el humo. */
export type WindLevel = 'ground' | 'aloft'

/** El campo de una altura. */
export const fieldOf = (grid: WindGrid, level: WindLevel): WindField => (level === 'ground' ? grid.suelo : grid.alto)

/** Los ocho rumbos, en castellano y desde el norte en el sentido de las agujas del reloj. */
const COMPASS = ['N', 'NE', 'E', 'SE', 'S', 'SO', 'O', 'NO'] as const
export type Compass = (typeof COMPASS)[number]

/** El viento en un punto, como se cuenta: la velocidad y de dónde viene. */
export interface WindReading {
  /** Km/h. */
  speed: number
  /** De dónde viene, en grados desde el norte en el sentido de las agujas: 0, del norte; 90, del este. */
  fromDeg: number
  /** De dónde viene, en ocho rumbos. */
  from: Compass
}

/** El viento en un punto para el cursor (el pie) y la Situación; null fuera de la malla. Por defecto, el de 10 m. */
export function windAt(grid: WindGrid, lon: number, lat: number, level: WindLevel = 'ground'): WindReading | null {
  const uv = [0, 0]
  if (!bilinear(grid, fieldOf(grid, level), lon, lat, uv)) return null
  const [u, v] = uv as [number, number]
  const fromDeg = ((Math.atan2(-u, -v) * 180) / Math.PI + 360) % 360
  return { speed: Math.hypot(u, v), fromDeg, from: COMPASS[Math.round(fromDeg / 45) % 8]! }
}

/** Un color, de 0 a 255. */
export type RGB = readonly [number, number, number]

/** Cómo se ve y se mueve una capa del viento: lo de la maqueta del cliente final (versiones 17.ª a 25.ª de la v23, y
 *  3.ª, 4.ª y 6.ª del cliente final). */
export interface WindStyle {
  level: WindLevel
  /** Partículas como mucho: las de una pantalla de 2560 × 1340. */
  maxParticles: number
  /** Partículas por cada ~1.300 px² de mapa. */
  density: number
  /** Px que avanza por km/h en 1/60 s. */
  speed: number
  /** Ancho de la cabeza de la estela, en px. */
  width: number
  /** Metros sobre el nivel del mar; en el mapa, exagerados como el relieve en 3D (×2,5). null: pegadas al relieve. */
  altitude: number | null
  /** Más cerca de la cámara que esta fracción de la distancia al centro de la vista, la estela se desvanece; 0, nunca. */
  nearFade: number
  color(speed: number): RGB
  opacity(speed: number): number
}

const mix = (a: RGB, b: RGB, t: number): RGB => [
  Math.round(a[0] + (b[0] - a[0]) * t),
  Math.round(a[1] + (b[1] - a[1]) * t),
  Math.round(a[2] + (b[2] - a[2]) * t),
]
/** Los colores por km/h, calculados una vez: se piden por cada partícula en cada fotograma. */
const GROUND_COLORS = Array.from({ length: 36 }, (_, kmh) => mix([110, 200, 255], [255, 255, 255], kmh / 35))
const ALOFT_COLORS = Array.from({ length: 61 }, (_, kmh): RGB => {
  const t = Math.max(0, Math.min(1, (kmh - 20) / 40))
  return [175 + 45 * t, 140 + 60 * t, 255]
})

/** El de 10 m, pegado al relieve: de cian a blanco con la velocidad (blanco desde 35 km/h). Colas de ~1 s y más
 *  opacas que en la v25: con el viento flojo del 26 jul (8–12 km/h) apenas se veían (16 oct). Con tope de 0,7 y
 *  la mitad de partículas que la maqueta: tapaban las carreteras y el perímetro (4 nov). */
export const GROUND: WindStyle = {
  level: 'ground',
  maxParticles: 1250,
  density: 0.5,
  speed: 0.07,
  width: 3,
  altitude: null,
  nearFade: 0,
  color: (kmh) => GROUND_COLORS[Math.min(35, Math.round(kmh))]!,
  opacity: (kmh) => Math.min(0.7, 0.5 + kmh / 30),
}

/** El de 850 hPa, flotando a 1.500 m: de violeta a lavanda (20 → 60 km/h), y se desvanece cerca de la cámara. */
export const ALOFT: WindStyle = {
  level: 'aloft',
  maxParticles: 750,
  density: 0.3,
  speed: 0.05,
  width: 3.8,
  altitude: 1500,
  nearFade: 0.7,
  color: (kmh) => ALOFT_COLORS[Math.min(60, Math.round(kmh))]!,
  opacity: (kmh) => Math.min(0.9, 0.4 + kmh / 60),
}

/** Las partículas de una capa por el tamaño del mapa (en px de CSS): una por cada ~1.300 px², entre 150 y su tope. Con
 *  un número fijo, en el móvil salía cuatro veces más denso. */
export function particleCount(style: WindStyle, width: number, height: number): number {
  return Math.max(150, Math.min(style.maxParticles, Math.round(((width * height) / 1300) * style.density)))
}
