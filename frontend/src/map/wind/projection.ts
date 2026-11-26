// De la pantalla al mapa, para el viento: las coordenadas de Mercator de MapLibre y el rayo de la cámara por un
// punto de la pantalla. En Mercator, x e y van de 0 a 1 (de oeste a este y de norte a sur) y la altura, en vueltas a la
// Tierra a esa latitud. Las matrices son de 4 × 4 por columnas, como las de WebGL: la de la capa lleva de Mercator a clip.

/** El radio de la Tierra de MapLibre. */
const EARTH_RADIUS = 6371008.8

// Las mismas cuentas que `toMercator` y `fromMercator` (`../mercator.ts`), de número en número: van en el bucle de
// cada partícula, y allí crear un par por llamada se notaba en el recolector de basura.

export const mercX = (lon: number) => (180 + lon) / 360
export const mercY = (lat: number) =>
  (180 - (180 / Math.PI) * Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360))) / 360
/** Metros de altura en unidades de Mercator, a una latitud. */
export const mercZ = (meters: number, lat: number) =>
  meters / (2 * Math.PI * EARTH_RADIUS * Math.cos((lat * Math.PI) / 180))
export const lonOf = (x: number) => x * 360 - 180
export const latOf = (y: number) => (360 / Math.PI) * Math.atan(Math.exp(((180 - y * 360) * Math.PI) / 180)) - 90

/** Una matriz de 4 × 4 por columnas. */
export type Mat4 = ArrayLike<number>

/** Un punto por la matriz, sin dividir por w: [x, y, z, w]. */
export function apply(m: Mat4, x: number, y: number, z: number): [number, number, number, number] {
  return [
    m[0]! * x + m[4]! * y + m[8]! * z + m[12]!,
    m[1]! * x + m[5]! * y + m[9]! * z + m[13]!,
    m[2]! * x + m[6]! * y + m[10]! * z + m[14]!,
    m[3]! * x + m[7]! * y + m[11]! * z + m[15]!,
  ]
}

/** La inversa (la de gl-matrix, `mat4.invert`); null si no tiene. */
export function invert(a: Mat4): number[] | null {
  const [a00, a01, a02, a03, a10, a11, a12, a13, a20, a21, a22, a23, a30, a31, a32, a33] = Array.from(a)
  const b00 = a00! * a11! - a01! * a10!
  const b01 = a00! * a12! - a02! * a10!
  const b02 = a00! * a13! - a03! * a10!
  const b03 = a01! * a12! - a02! * a11!
  const b04 = a01! * a13! - a03! * a11!
  const b05 = a02! * a13! - a03! * a12!
  const b06 = a20! * a31! - a21! * a30!
  const b07 = a20! * a32! - a22! * a30!
  const b08 = a20! * a33! - a23! * a30!
  const b09 = a21! * a32! - a22! * a31!
  const b10 = a21! * a33! - a23! * a31!
  const b11 = a22! * a33! - a23! * a32!
  const det = b00 * b11 - b01 * b10 + b02 * b09 + b03 * b08 - b04 * b07 + b05 * b06
  if (!det) return null
  const d = 1 / det
  return [
    (a11! * b11 - a12! * b10 + a13! * b09) * d,
    (a02! * b10 - a01! * b11 - a03! * b09) * d,
    (a31! * b05 - a32! * b04 + a33! * b03) * d,
    (a22! * b04 - a21! * b05 - a23! * b03) * d,
    (a12! * b08 - a10! * b11 - a13! * b07) * d,
    (a00! * b11 - a02! * b08 + a03! * b07) * d,
    (a32! * b02 - a30! * b05 - a33! * b01) * d,
    (a20! * b05 - a22! * b02 + a23! * b01) * d,
    (a10! * b10 - a11! * b08 + a13! * b06) * d,
    (a01! * b08 - a00! * b10 - a03! * b06) * d,
    (a30! * b04 - a31! * b02 + a33! * b00) * d,
    (a21! * b02 - a20! * b04 - a23! * b00) * d,
    (a11! * b07 - a10! * b09 - a12! * b06) * d,
    (a00! * b09 - a01! * b07 + a02! * b06) * d,
    (a31! * b01 - a30! * b03 - a32! * b00) * d,
    (a20! * b03 - a21! * b01 + a22! * b00) * d,
  ]
}

/** El rayo de la cámara por un punto de la pantalla (nx, ny, de −1 a 1), del plano cercano al lejano: el origen y el
 *  recorrido, en Mercator. `inverse`: la inversa de la matriz de la capa. */
function ray(inverse: Mat4, nx: number, ny: number) {
  const a = apply(inverse, nx, ny, -1)
  const b = apply(inverse, nx, ny, 1)
  const [ax, ay, az] = [a[0] / a[3], a[1] / a[3], a[2] / a[3]]
  return { ax, ay, az, dx: b[0] / b[3] - ax, dy: b[1] / b[3] - ay, dz: b[2] / b[3] - az }
}

/** Dónde toca el relieve el rayo por un punto de la pantalla, [x, y, z] en Mercator; null si no llega (el cielo, o
 *  más allá del plano lejano). Avanza por el rayo, con pasos más cortos cerca de la cámara, y afina con bisecciones.
 *  `heightAt`: los metros del relieve en un punto de Mercator, y `kz`, de esos metros a unidades de Mercator con la
 *  exageración. Sin relieve (`null`), el suelo llano a 0 m. */
export function rayToRelief(
  inverse: Mat4,
  nx: number,
  ny: number,
  heightAt: ((x: number, y: number) => number) | null,
  kz: number,
): [number, number, number] | null {
  const { ax, ay, az, dx, dy, dz } = ray(inverse, nx, ny)
  const below = (t: number) => az + dz * t <= (heightAt ? heightAt(ax + dx * t, ay + dy * t) * kz : 0)
  for (let i = 1, t0 = 0; i <= 40; i++) {
    const t1 = (i / 40) ** 2
    if (below(t1)) {
      let [lo, hi] = [t0, t1]
      for (let j = 0; j < 6; j++) {
        const mid = (lo + hi) / 2
        if (below(mid)) hi = mid
        else lo = mid
      }
      return [ax + dx * hi, ay + dy * hi, az + dz * hi]
    }
    t0 = t1
  }
  return null
}

/** Dónde corta el rayo por un punto de la pantalla el plano de altura `z` (en Mercator), [x, y]; null si no lo corta
 *  entre el plano cercano y el lejano. */
export function pointOnPlane(inverse: Mat4, nx: number, ny: number, z: number): [number, number] | null {
  const { ax, ay, az, dx, dy, dz } = ray(inverse, nx, ny)
  const t = (z - az) / dz
  if (!(t >= 0 && t <= 1)) return null
  return [ax + dx * t, ay + dy * t]
}

/** La altura de la cámara, en Mercator: desde el plano cercano, hacia atrás por el rayo del centro de la pantalla.
 *  `nearZ` y `farZ`, las distancias de la cámara a sus planos cercano y lejano (las de MapLibre). */
export function cameraZ(inverse: Mat4, nearZ: number, farZ: number): number {
  const { az, dz } = ray(inverse, 0, 0)
  return az - (dz * nearZ) / (farZ - nearZ)
}

/** Los grados de longitud que avanza un píxel de la pantalla a una distancia de la cámara: `centerW`, la del punto
 *  del centro de la vista a la altura de las partículas (su w), frente a `seaW`, la del nivel del mar. Entre la
 *  vigésima parte y vez y media de lo que avanza a ese zoom. */
export function degreesPerPixel(zoom: number, centerW: number, seaW: number): number {
  return (360 / (512 * 2 ** zoom)) * Math.max(0.05, Math.min(1.5, centerW / seaW))
}
