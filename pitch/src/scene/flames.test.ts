import { describe, expect, it } from 'vitest'
import { flameLines } from './flames'

describe('flameLines', () => {
  const [w, h] = [40, 40]
  const all = new Float32Array(w * h).fill(1)
  const at = (x: number, y: number) => x + w * y

  it('de una banda que arde se queda con un solo trazo, su eje: ni una mancha ni un lazo alrededor', () => {
    const band = new Float32Array(w * h)
    for (let y = 18; y < 23; y++) for (let x = 5; x < 35; x++) band[at(x, y)] = 1
    const lines = flameLines(band, all, w, h)
    for (let x = 10; x < 30; x++) {
      const column = [17, 18, 19, 20, 21, 22, 23].map((y) => lines[at(x, y)]!)
      expect(column.filter((v) => v === 1)).toHaveLength(1)
    }
  })

  it('un frente fino se queda entero', () => {
    const front = new Float32Array(w * h)
    for (let x = 5; x < 35; x++) front[at(x, 20)] = 1
    const lines = flameLines(front, all, w, h)
    for (let x = 5; x < 35; x++) expect(lines[at(x, 20)]!).toBe(1)
  })

  it('sin puntitos sueltos: lo que arde en un trazo muy corto no da llama', () => {
    const speck = new Float32Array(w * h)
    for (let y = 10; y < 12; y++) for (let x = 10; x < 13; x++) speck[at(x, y)] = 1
    expect(flameLines(speck, all, w, h).every((v) => v === 0)).toBe(true)
  })

  it('no hay llamas fuera de los frentes activos (lejos de ellos, los puntos de fuego son sueltos)', () => {
    const front = new Float32Array(w * h)
    for (let x = 5; x < 35; x++) front[at(x, 20)] = 1
    const nowhere = new Float32Array(w * h)
    expect(flameLines(front, nowhere, w, h).every((v) => v === 0)).toBe(true)
  })
})
