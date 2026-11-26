import { Vector3 } from 'three'
import { describe, expect, it } from 'vitest'
import { EARTH_CENTER, altitude } from './coords'
import { globeFlight } from './flight'

describe('globeFlight', () => {
  const far = EARTH_CENTER.clone().add(new Vector3(-0.1, -0.3, 1).normalize().multiplyScalar(230_000))
  const near = new Vector3(-180, -400, 520)

  it('sale del primer encuadre y llega al segundo', () => {
    expect(globeFlight(far, near, 0).distanceTo(far)).toBeLessThan(1e-3)
    expect(globeFlight(far, near, 1).distanceTo(near)).toBeLessThan(1e-3)
  })

  it('baja la altura en progresión geométrica: a mitad de camino, la media geométrica', () => {
    const middle = altitude(globeFlight(far, near, 0.5))
    expect(middle).toBeCloseTo(Math.sqrt(altitude(far) * altitude(near)), 0)
  })

  it('nunca atraviesa la Tierra', () => {
    for (let k = 0; k <= 1; k += 0.05) expect(altitude(globeFlight(far, near, k))).toBeGreaterThan(400)
  })
})
