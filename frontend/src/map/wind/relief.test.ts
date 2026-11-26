import { describe, expect, it } from 'vitest'

import { type LonLatBox, tileBox } from '../mercator'
import { decodeTerrarium, ReliefHeights } from './relief'

describe('las teselas Terrarium', () => {
  it('dan los metros de cada píxel: R·256 + G + B/256 − 32.768', () => {
    const rgba = [128, 0, 0, 255, 128, 100, 128, 255, 127, 255, 0, 255]
    expect(Array.from(decodeTerrarium(rgba))).toEqual([0, 100.5, -1])
  })
})

/** El centro del píxel (col, fila) de la tesela (x, y) de z10, en Mercator. */
const pixel = (x: number, y: number, col: number, row: number) => [
  (x * 256 + col + 0.5) / 2 ** 18,
  (y * 256 + row + 0.5) / 2 ** 18,
]
/** Una tesela de 256 × 256 con la altura de cada píxel. */
const tile = (height: (col: number, row: number) => number) =>
  Float32Array.from({ length: 256 * 256 }, (_, i) => height(i % 256, Math.floor(i / 256)))
/** La caja de las teselas de z10 de x0 a x1 en la fila y, algo por dentro. */
const boxOf = (x0: number, x1: number, y: number): LonLatBox => {
  const [west, south] = tileBox([10, x0, y])
  const [, , east, north] = tileBox([10, x1, y])
  const pad = 0.001
  return [west + pad, south + pad, east - pad, north - pad]
}

describe('las alturas del relieve para el viento a 10 m', () => {
  it('son las de las teselas de z10 de la caja que se carga', async () => {
    const relief = new ReliefHeights(async (z, x, y) => (z === 10 ? tile(() => x * 1000 + y) : null))
    await relief.load(boxOf(500, 501, 380))
    expect(relief.heightAt(...(pixel(500, 380, 9, 9) as [number, number]))).toBe(500380)
    expect(relief.heightAt(...(pixel(501, 380, 9, 9) as [number, number]))).toBe(501380)
    expect(relief.heightAt(...(pixel(502, 380, 9, 9) as [number, number]))).toBe(0) // fuera de la caja
  })

  it('entre píxeles, la mezcla de los de alrededor, también entre dos teselas', async () => {
    const relief = new ReliefHeights(async (_z, x) => (x === 500 ? tile((col) => col * 10) : tile(() => 1000)))
    await relief.load(boxOf(500, 501, 380))
    expect(relief.heightAt(...(pixel(500, 380, 5, 7) as [number, number]))).toBeCloseTo(50)
    expect(relief.heightAt(...(pixel(500, 380, 5.5, 7) as [number, number]))).toBeCloseTo(55)
    // entre la última columna de la del oeste (2.550 m) y la primera de la del este (1.000 m)
    expect(relief.heightAt(...(pixel(500, 380, 255.5, 7) as [number, number]))).toBeCloseTo(1775)
  })

  it('sin tesela (fuera del relieve sin conexión, o sin red), 0 m', async () => {
    const relief = new ReliefHeights(async (_z, x) => (x === 500 ? tile(() => 700) : null))
    await relief.load(boxOf(500, 501, 380))
    expect(relief.heightAt(...(pixel(500, 380, 100, 100) as [number, number]))).toBe(700)
    expect(relief.heightAt(...(pixel(501, 380, 100, 100) as [number, number]))).toBe(0)
  })
})
