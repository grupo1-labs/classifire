import { describe, expect, it } from 'vitest'

import { colorDifference, deltaE2000, type Lab, over, simulate, toLab, type Vision } from './colorVision'
import type { Rgb } from './styles'

/** Cada canal, a 1,5 de lo esperado: Chrome redondea sus matrices a tres decimales y el resultado a 8 bits, y cerca del
 *  negro la curva de sRGB agranda la diferencia (el azul del rojo puro con tritanopía: 16 en Chrome, 14,9 aquí). */
function expectRgb(actual: Rgb, expected: Rgb) {
  actual.forEach((channel, i) => expect(Math.abs(channel - expected[i]!)).toBeLessThanOrEqual(1.5))
}

describe('ΔE2000', () => {
  // Sharma, Wu y Dalal (2005), tabla 1: los pares que cubren el giro del azul, el salto del tono en 0° y 180°, las
  // diferencias grandes y las claridades muy bajas. Coinciden con skimage.color.deltaE_ciede2000.
  const SHARMA: [Lab, Lab, number][] = [
    [[50, 2.6772, -79.7751], [50, 0, -82.7485], 2.0425],
    [[50, -1.3802, -84.2814], [50, 0, -82.7485], 1.0],
    [[50, 0, 0], [50, -1, 2], 2.3669],
    [[50, 2.49, -0.001], [50, -2.49, 0.0009], 7.1792],
    [[50, 2.49, -0.001], [50, -2.49, 0.0011], 7.2195],
    [[50, -0.001, 2.49], [50, 0.0009, -2.49], 4.8045],
    [[50, -0.001, 2.49], [50, 0.0011, -2.49], 4.7461],
    [[50, 2.5, 0], [50, 0, -2.5], 4.3065],
    [[50, 2.5, 0], [73, 25, -18], 27.1492],
    [[50, 2.5, 0], [61, -5, 29], 22.8977],
    [[50, 2.5, 0], [56, -27, -3], 31.903],
    [[50, 2.5, 0], [58, 24, 15], 19.4535],
    [[60.2574, -34.0099, 36.2677], [60.4626, -34.1751, 39.4387], 1.2644],
    [[22.7233, 20.0904, -46.694], [23.0331, 14.973, -42.5619], 2.0373],
    [[90.8027, -2.0831, 1.441], [91.1528, -1.6435, 0.0447], 1.4441],
    [[2.0776, 0.0795, -1.135], [0.9033, -0.0636, -0.5514], 0.9082],
  ]

  it.each(SHARMA)('%j frente a %j: %s', (a, b, expected) => {
    expect(deltaE2000(a, b)).toBeCloseTo(expected, 4)
    expect(deltaE2000(b, a)).toBeCloseTo(expected, 4)
  })

  it('pasa sRGB a CIELAB con el blanco D65', () => {
    const lab = (rgb: Rgb) => toLab(rgb).map((v) => Math.round(v * 100) / 100 + 0)
    expect(lab([255, 255, 255])).toEqual([100, 0, 0])
    expect(lab([255, 0, 0])).toEqual([53.24, 80.09, 67.2])
    expect(lab([0, 0, 255])).toEqual([32.3, 79.19, -107.86])
  })
})

describe('las simulaciones de daltonismo', () => {
  // Lo que pinta Chrome con `Emulation.setEmulatedVisionDeficiency`, leído de una captura: las mismas matrices de
  // Machado et al. (2009), con severidad 1, en RGB lineal.
  const CHROME: [Rgb, Record<Exclude<Vision, 'normal'>, Rgb>][] = [
    [[255, 0, 0], { deuteranopia: [163, 144, 0], protanopia: [109, 95, 0], tritanopia: [255, 0, 16] }],
    [[0, 255, 0], { deuteranopia: [239, 214, 58], protanopia: [255, 229, 0], tritanopia: [0, 247, 217] }],
    [[0, 0, 255], { deuteranopia: [0, 61, 251], protanopia: [0, 89, 255], tritanopia: [0, 107, 150] }],
    [[200, 30, 110], { deuteranopia: [120, 117, 106], protanopia: [75, 86, 112], tritanopia: [217, 0, 69] }],
    [[0, 220, 255], { deuteranopia: [167, 192, 255], protanopia: [195, 212, 255], tritanopia: [0, 233, 231] }],
  ]

  it.each(CHROME)('%j sale como en Chrome', (rgb, expected) => {
    for (const [vision, color] of Object.entries(expected)) expectRgb(simulate(rgb, vision as Vision), color)
    expectRgb(simulate(rgb, 'normal'), rgb)
  })

  it('los grises no cambian', () => {
    for (const vision of ['deuteranopia', 'protanopia', 'tritanopia'] as const) {
      expectRgb(simulate([128, 128, 128], vision), [128, 128, 128])
      expectRgb(simulate([255, 255, 255], vision), [255, 255, 255])
    }
  })

  it('la diferencia es la ΔE2000 de lo que ve cada uno: el rojo y el verde se acercan mucho con deuteranopía', () => {
    // Con skimage, sobre lo que pinta Chrome (tabla de arriba).
    const red: Rgb = [255, 0, 0]
    const green: Rgb = [0, 255, 0]
    expect(colorDifference(red, green, 'normal')).toBeCloseTo(86.61, 1)
    expect(Math.abs(colorDifference(red, green, 'deuteranopia') - 19.51)).toBeLessThan(0.5)
    expect(Math.abs(colorDifference(red, green, 'protanopia') - 42.36)).toBeLessThan(0.5)
    expect(Math.abs(colorDifference(red, green, 'tritanopia') - 75.65)).toBeLessThan(0.5)
  })
})

describe('over', () => {
  it('mezcla como WebGL, en los valores de 8 bits: el color por su alfa y lo de debajo por el resto', () => {
    expect(over([200, 30, 110], 255, [0, 0, 0])).toEqual([200, 30, 110])
    expect(over([200, 30, 110], 0, [10, 20, 30])).toEqual([10, 20, 30])
    const half = over([255, 0, 0], 150, [0, 0, 255])
    expect(half[0]).toBeCloseTo(150, 6)
    expect(half[2]).toBeCloseTo(105, 6)
  })
})
