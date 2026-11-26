import { describe, expect, it } from 'vitest'
import { worley } from './noise3d'

describe('worley', () => {
  const size = 24
  const field = worley(size, 4, 7)
  const at = (x: number, y: number, z: number) => field[x + size * (y + size * z)]!

  it('sale siempre igual con la misma semilla, y distinto con otra', () => {
    expect(worley(size, 4, 7)).toEqual(field)
    expect(worley(size, 4, 8)).not.toEqual(field)
  })

  it('va de 0 a 1, con bolas: 1 en el centro de cada una', () => {
    let min = 1
    let max = 0
    for (const v of field) {
      min = Math.min(min, v)
      max = Math.max(max, v)
    }
    expect(min).toBeGreaterThanOrEqual(0)
    expect(max).toBeGreaterThan(0.9)
    expect(max).toBeLessThanOrEqual(1)
  })

  it('se repite sin costura: el salto entre la última fila y la primera es como entre dos filas cualesquiera', () => {
    let seam = 0
    let inside = 0
    for (let z = 0; z < size; z++) {
      for (let y = 0; y < size; y++) {
        seam += Math.abs(at(size - 1, y, z) - at(0, y, z))
        inside += Math.abs(at(size / 2, y, z) - at(size / 2 + 1, y, z))
      }
    }
    expect(seam).toBeLessThan(2 * inside)
  })
})
