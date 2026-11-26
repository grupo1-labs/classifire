import { describe, expect, it } from 'vitest'
import { K, RELIEF, RELIEF_SCALE, SURROUNDINGS } from './coords'
import { createRelief } from './relief'

describe('createRelief', () => {
  const { width, height } = RELIEF
  /** Un relieve de prueba: 1000 m en todas partes, salvo una columna de 2000 m en el centro. */
  const data = new Uint16Array(width * height).fill(1000)
  const middle = Math.floor(width / 2) + width * Math.floor(height / 2)
  data[middle] = 2000
  const heightAt = createRelief(data)
  const cell = SURROUNDINGS.width / width
  const xOf = (col: number) => SURROUNDINGS.center.x - SURROUNDINGS.width / 2 + (col + 0.5) * cell
  const yOf = (row: number) => SURROUNDINGS.center.y + SURROUNDINGS.height / 2 - (row + 0.5) * (SURROUNDINGS.height / height)

  it('da la altura en unidades de la escena, con la exageración vertical', () => {
    expect(heightAt(SURROUNDINGS.center.x + 300, SURROUNDINGS.center.y + 200)).toBeCloseTo(1000 * K * RELIEF_SCALE)
  })

  it('interpola entre muestras', () => {
    const col = Math.floor(width / 2)
    const row = Math.floor(height / 2)
    expect(heightAt(xOf(col), yOf(row))).toBeCloseTo(2000 * K * RELIEF_SCALE)
    expect(heightAt(xOf(col) + cell / 2, yOf(row))).toBeCloseTo(1500 * K * RELIEF_SCALE)
  })

  it('se funde con el globo liso en los bordes y fuera del entorno', () => {
    expect(heightAt(SURROUNDINGS.center.x + SURROUNDINGS.width / 2 - 1, SURROUNDINGS.center.y)).toBeLessThan(0.5)
    expect(heightAt(SURROUNDINGS.center.x + SURROUNDINGS.width, SURROUNDINGS.center.y)).toBe(0)
  })
})
