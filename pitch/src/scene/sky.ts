import { Color, MathUtils, Matrix3 } from 'three'
import { ecefToScene } from './coords'

/** Ángulo de rotación de la Tierra (tiempo sidéreo medio de Greenwich), en grados (fórmula de la IAU). */
export function siderealAngle(utcMillis: number): number {
  const julianDate = utcMillis / 86_400_000 + 2440587.5
  return MathUtils.euclideanModulo(280.46061837 + 360.98564736629 * (julianDate - 2451545.0), 360)
}

/** De la escena al cielo (coordenadas celestes J2000) en ese instante: lo contrario de `celestialToScene`. */
export function sceneToCelestial(utcMillis: number): Matrix3 {
  const theta = MathUtils.degToRad(siderealAngle(utcMillis))
  const c = Math.cos(theta)
  const s = Math.sin(theta)
  // prettier-ignore
  const earthToSky = new Matrix3().set(
    c, -s, 0,
    s, c, 0,
    0, 0, 1,
  )
  return earthToSky.multiply(new Matrix3().setFromMatrix4(ecefToScene()).transpose())
}

/** Del cielo a la escena en ese instante (la inversa de `sceneToCelestial`): una sola matriz para todas las estrellas. */
export function celestialToSceneMatrix(utcMillis: number): Matrix3 {
  return sceneToCelestial(utcMillis).transpose()
}

/**
 * El color de una estrella por su índice B−V: su temperatura (Ballesteros, 2012) y el color de un
 * cuerpo negro a esa temperatura, a medio camino del blanco, que es como se ven a simple vista.
 */
export function starColor(bv: number): Color {
  const kelvin = 4600 * (1 / (0.92 * bv + 1.7) + 1 / (0.92 * bv + 0.62))
  const t = kelvin / 100
  const r = t <= 66 ? 255 : 329.698727446 * (t - 60) ** -0.1332047592
  const g = t <= 66 ? 99.4708025861 * Math.log(t) - 161.1195681661 : 288.1221695283 * (t - 60) ** -0.0755148492
  const b = t >= 66 ? 255 : t <= 19 ? 0 : 138.5177312231 * Math.log(t - 10) - 305.0447927307
  const rgb = [r, g, b].map((c) => MathUtils.clamp(c, 0, 255) / 255)
  const max = Math.max(...rgb)
  const [cr, cg, cb] = rgb.map((c) => 0.5 + (0.5 * c) / max) as [number, number, number]
  return new Color().setRGB(cr, cg, cb, 'srgb')
}
