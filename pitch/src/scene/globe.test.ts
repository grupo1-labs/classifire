import { MathUtils } from 'three'
import { describe, expect, it } from 'vitest'
import { cloudDrift } from './globe'

describe('cloudDrift', () => {
  it('las nubes se mueven, pero no giran sin tope: en una hora no pasan de unos grados', () => {
    expect(Math.abs(cloudDrift(20))).toBeGreaterThan(MathUtils.degToRad(0.5))
    for (let seconds = 0; seconds <= 3600; seconds += 5) expect(Math.abs(cloudDrift(seconds))).toBeLessThanOrEqual(MathUtils.degToRad(3))
  })
})
