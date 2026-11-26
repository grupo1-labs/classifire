import { Vector3 } from 'three'
import { describe, expect, it } from 'vitest'
import { hazeDensity } from './hazeDensity'
import { satellitePosition } from './orbit'

describe('hazeDensity', () => {
  it('pone una bruma ligera al mirar el incendio desde 60 km, inversa a la altura', () => {
    expect(hazeDensity(new Vector3(-195, 10, 600)) * 600).toBeCloseTo(0.11, 3)
  })

  it('no pone bruma desde la órbita, tampoco cuando el satélite ya ha rodeado la Tierra', () => {
    for (const minutes of [0, 6, 7, 10]) expect(hazeDensity(satellitePosition(minutes * 60))).toBe(0)
  })
})
