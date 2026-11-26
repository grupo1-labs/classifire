import { describe, expect, it } from 'vitest'
import type { Slide } from './deck'
import { sceneValue } from './sceneValue'

const plain: Slide = { id: 'plana', frames: [0, 0], framing: { position: [0, 0, 1], target: [0, 0, 0], lens: 35 }, blend: 2 }
const keyed: Slide = {
  ...plain,
  id: 'con-claves',
  scene: {
    comparison: [
      [0, 0],
      [24, 1],
    ],
  },
}

describe('sceneValue', () => {
  it('vale 0 en una diapositiva que no lo usa', () => {
    expect(sceneValue(plain, 'comparison', 100)).toBe(0)
  })

  it('sigue las claves de la diapositiva a lo largo de su tramo', () => {
    expect(sceneValue(keyed, 'comparison', 12)).toBe(0.5)
    expect(sceneValue(keyed, 'comparison', 30)).toBe(1)
  })

  it('al cambiar de diapositiva parte de donde estaba y llega en los segundos de su blend, como la cámara', () => {
    expect(sceneValue(plain, 'comparison', 0, { from: 1, elapsed: 0 })).toBe(1)
    expect(sceneValue(plain, 'comparison', 0, { from: 1, elapsed: 1 })).toBe(0.5)
    expect(sceneValue(plain, 'comparison', 0, { from: 1, elapsed: 2 })).toBe(0)
  })

  it('lo que la diapositiva corta (cut) salta a su valor al entrar, sin fundirse; lo demás se funde', () => {
    const cut: Slide = { ...keyed, cut: ['comparison'] }
    for (const elapsed of [0, 1, 2]) expect(sceneValue(cut, 'comparison', 12, { from: 5, elapsed })).toBe(0.5)
    expect(sceneValue(cut, 'swath', 0, { from: 1, elapsed: 1 })).toBe(0.5)
  })

  it('con cut: false, se funde aunque la diapositiva lo corte', () => {
    const cut: Slide = { ...keyed, cut: ['comparison'] }
    expect(sceneValue(cut, 'comparison', 12, { from: 5, elapsed: 0 }, { cut: false })).toBe(5)
    expect(sceneValue(cut, 'comparison', 12, { from: 5, elapsed: 1 }, { cut: false })).toBe(2.75)
    expect(sceneValue(cut, 'comparison', 12, { from: 5, elapsed: 2 }, { cut: false })).toBe(0.5)
  })
})
