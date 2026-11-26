import { describe, expect, it } from 'vitest'
import { flameVisibility } from './ground'

describe('flameVisibility', () => {
  it('las llamas se ven en oblicuo y no en vertical (desde el satélite, en True Color, no se ven)', () => {
    expect(flameVisibility(-Math.sin((40 * Math.PI) / 180))).toBe(1) // el incendio, a 40°
    expect(flameVisibility(-1)).toBe(0) // el problema, en vertical
  })
})
