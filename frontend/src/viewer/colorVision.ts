/** Cómo ve un color una persona con daltonismo y cuánto se distinguen dos colores: lo que mide la prueba de los colores
 *  de los datos (`styles.test.ts`). */
import type { Rgb } from './styles'

export type Vision = 'normal' | 'deuteranopia' | 'protanopia' | 'tritanopia'

/** La visión normal y los tres daltonismos completos: sin verde (deuteranopía), sin rojo (protanopía) y sin azul
 *  (tritanopía). */
export const VISIONS: Vision[] = ['normal', 'deuteranopia', 'protanopia', 'tritanopia']

/** CIELAB: claridad, eje verde–rojo y eje azul–amarillo. */
export type Lab = [number, number, number]

type Matrix = [Rgb, Rgb, Rgb]

/** Machado, Oliveira y Fernandes (2009), con severidad 1, sobre RGB lineal: las mismas que usa Chrome para su emulación
 *  (`Emulation.setEmulatedVisionDeficiency`), así que la prueba mide lo que enseñan sus capturas. */
const MACHADO: Record<Exclude<Vision, 'normal'>, Matrix> = {
  deuteranopia: [
    [0.367322, 0.860646, -0.227968],
    [0.280085, 0.672501, 0.047413],
    [-0.01182, 0.04294, 0.968881],
  ],
  protanopia: [
    [0.152286, 1.052583, -0.204868],
    [0.114503, 0.786281, 0.099216],
    [-0.003882, -0.048116, 1.051998],
  ],
  tritanopia: [
    [1.255528, -0.076749, -0.178779],
    [-0.078411, 0.930809, 0.147602],
    [0.004733, 0.691367, 0.3039],
  ],
}

/** De sRGB a XYZ, con el blanco D65. */
const SRGB_TO_XYZ: Matrix = [
  [0.4124564, 0.3575761, 0.1804375],
  [0.2126729, 0.7151522, 0.072175],
  [0.0193339, 0.119192, 0.9503041],
]
const WHITE_D65: Rgb = [0.95047, 1, 1.08883]

const multiply = (m: Matrix, [x, y, z]: Rgb): Rgb =>
  m.map(([a, b, c]) => a * x + b * y + c * z) as Rgb

/** De 0–255 en sRGB a 0–1 en RGB lineal, y al revés (sin redondear). */
const toLinear = (rgb: Rgb) =>
  rgb.map((v) => {
    const c = v / 255
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  }) as Rgb
const fromLinear = (linear: Rgb) =>
  linear.map((l) => {
    const c = Math.min(1, Math.max(0, l))
    return 255 * (c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055)
  }) as Rgb

/** El color como lo ve cada visión, en 0–255 sin redondear. */
export function simulate(rgb: Rgb, vision: Vision): Rgb {
  if (vision === 'normal') return rgb
  return fromLinear(multiply(MACHADO[vision], toLinear(rgb)))
}

/** Un color de sRGB (0–255) en CIELAB, con el blanco D65. */
export function toLab(rgb: Rgb): Lab {
  const f = (t: number) => (t > (6 / 29) ** 3 ? Math.cbrt(t) : t / (3 * (6 / 29) ** 2) + 4 / 29)
  const [fx, fy, fz] = multiply(SRGB_TO_XYZ, toLinear(rgb)).map((v, i) => f(v / WHITE_D65[i]!))
  return [116 * fy! - 16, 500 * (fx! - fy!), 200 * (fy! - fz!)]
}

const DEG = Math.PI / 180

/** El tono en grados, de 0 a 360; sin croma, 0. */
const hue = (a: number, b: number) => (a === 0 && b === 0 ? 0 : (Math.atan2(b, a) / DEG + 360) % 360)

/** La diferencia de color CIEDE2000 (Sharma, Wu y Dalal, 2005), con kL = kC = kH = 1. Hacia 1, el umbral de lo que se
 *  nota con dos parches grandes juntos. */
export function deltaE2000([l1, a1, b1]: Lab, [l2, a2, b2]: Lab): number {
  const meanC = (Math.hypot(a1, b1) + Math.hypot(a2, b2)) / 2
  const g = 0.5 * (1 - Math.sqrt(meanC ** 7 / (meanC ** 7 + 25 ** 7)))
  const c1 = Math.hypot((1 + g) * a1, b1)
  const c2 = Math.hypot((1 + g) * a2, b2)
  const h1 = hue((1 + g) * a1, b1)
  const h2 = hue((1 + g) * a2, b2)
  const chroma = c1 * c2 !== 0

  let dh = h2 - h1
  if (!chroma) dh = 0
  else if (dh > 180) dh -= 360
  else if (dh < -180) dh += 360
  const dL = l2 - l1
  const dC = c2 - c1
  const dH = 2 * Math.sqrt(c1 * c2) * Math.sin((dh / 2) * DEG)

  const meanL = (l1 + l2) / 2
  const meanCp = (c1 + c2) / 2
  let meanH = h1 + h2
  if (chroma) meanH = Math.abs(h1 - h2) <= 180 ? meanH / 2 : meanH < 360 ? (meanH + 360) / 2 : (meanH - 360) / 2
  const t =
    1 -
    0.17 * Math.cos((meanH - 30) * DEG) +
    0.24 * Math.cos(2 * meanH * DEG) +
    0.32 * Math.cos((3 * meanH + 6) * DEG) -
    0.2 * Math.cos((4 * meanH - 63) * DEG)
  const dTheta = 30 * Math.exp(-(((meanH - 275) / 25) ** 2))
  const rC = 2 * Math.sqrt(meanCp ** 7 / (meanCp ** 7 + 25 ** 7))
  const sL = 1 + (0.015 * (meanL - 50) ** 2) / Math.sqrt(20 + (meanL - 50) ** 2)
  const sC = 1 + 0.045 * meanCp
  const sH = 1 + 0.015 * meanCp * t
  const rT = -Math.sin(2 * dTheta * DEG) * rC
  return Math.sqrt((dL / sL) ** 2 + (dC / sC) ** 2 + (dH / sH) ** 2 + rT * (dC / sC) * (dH / sH))
}

/** Cuánto se distinguen dos colores para esa visión: la ΔE2000 de cómo los ve. */
export function colorDifference(a: Rgb, b: Rgb, vision: Vision): number {
  return deltaE2000(toLab(simulate(a, vision)), toLab(simulate(b, vision)))
}

/** Un color pintado con un alfa (0–255) encima de otro, como mezcla WebGL en deck.gl: en los valores de 8 bits, sin
 *  pasar a lineal. */
export function over(color: Rgb, alpha: number, under: Rgb): Rgb {
  const a = alpha / 255
  return color.map((c, i) => c * a + under[i]! * (1 - a)) as Rgb
}
