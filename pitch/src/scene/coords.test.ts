import { describe, expect, it } from 'vitest'
import { SCENE, curvatureDrop, surfacePoint } from './coords'

describe('surfacePoint', () => {
  it('pone el centro de la escena en el origen', () => {
    expect(surfacePoint(SCENE.lat, SCENE.lon).length()).toBeLessThan(0.01)
  })

  it('deja el norte en +Y y el este en +X, a 1:100', () => {
    const north = surfacePoint(SCENE.lat + 1, SCENE.lon)
    const east = surfacePoint(SCENE.lat, SCENE.lon + 1)
    expect(north.y).toBeCloseTo(1112, -1) // 1° de latitud son 111,2 km
    expect(Math.abs(north.x)).toBeLessThan(0.01)
    expect(east.x).toBeCloseTo(847, -1) // 1° de longitud a 40,38° N son 84,7 km
    expect(Math.abs(east.y)).toBeLessThan(10) // lo que se curva el paralelo
  })

  it('baja con la curvatura de la Tierra lo que dice curvatureDrop', () => {
    const east = surfacePoint(SCENE.lat, SCENE.lon + 1)
    expect(-east.z).toBeCloseTo(curvatureDrop(east.x, east.y), 1)
  })
})
