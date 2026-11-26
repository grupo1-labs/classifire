import { Vector3 } from 'three'
import { describe, expect, it } from 'vitest'
import { EARTH_CENTER, EARTH_RADIUS, ORBIT_ALTITUDE, altitude } from './coords'
import { TRACK, scanAlong, satelliteAttitude, satellitePosition, swathEnds } from './orbit'

/** El punto de la superficie justo debajo del satélite. */
function nadir(seconds: number): Vector3 {
  const up = satellitePosition(seconds).sub(EARTH_CENTER).normalize()
  return EARTH_CENTER.clone().addScaledVector(up, EARTH_RADIUS)
}

describe('satellitePosition', () => {
  it('pasa sobre la vertical de la escena en el segundo 0, a 786 km', () => {
    expect(satellitePosition(0).distanceTo(new Vector3(0, 0, ORBIT_ALTITUDE))).toBeLessThan(1e-6)
  })

  it('vuela por la traza descendente a 7,5 km/s', () => {
    const step = satellitePosition(1).sub(satellitePosition(0))
    expect(step.length()).toBeCloseTo(75, 1)
    expect(step.normalize().dot(TRACK)).toBeCloseTo(1, 4)
  })

  it('sigue la curvatura de la Tierra: en 10 min sigue a 786 km de altura', () => {
    for (const seconds of [60, 300, 600]) expect(altitude(satellitePosition(seconds))).toBeCloseTo(ORBIT_ALTITUDE, 3)
  })

  it('da una vuelta a la Tierra en unos 100 min, como Sentinel-2', () => {
    // a 7,5 km/s y 786 km de altura salen 99,9 min: a los 100 min está a menos de 50 km de donde empezó
    expect(satellitePosition(100 * 60).distanceTo(satellitePosition(0))).toBeLessThan(500)
  })
})

describe('la línea de barrido (push-broom)', () => {
  it('pasa bajo el satélite, sobre la superficie de la Tierra', () => {
    for (const seconds of [-60, -6, 0, 7, 120]) {
      const [a, b] = swathEnds(seconds)
      const middle = a.clone().add(b).multiplyScalar(0.5)
      // el punto medio de una cuerda de 290 km queda 1,65 km bajo la superficie
      expect(middle.distanceTo(nadir(seconds))).toBeLessThan(20)
      expect(altitude(a)).toBeCloseTo(0, 3)
      expect(altitude(b)).toBeCloseTo(0, 3)
    }
  })

  it('mide 290 km y es perpendicular a la traza', () => {
    for (const seconds of [-60, 0, 120]) {
      const [a, b] = swathEnds(seconds)
      const across = b.clone().sub(a)
      expect(across.length()).toBeCloseTo(2900, -1)
      const heading = satellitePosition(seconds + 0.01).sub(satellitePosition(seconds)).normalize()
      expect(across.normalize().dot(heading)).toBeCloseTo(0, 6)
    }
  })

  it('avanza sobre el suelo a 6,7 km/s: 7,5 km/s a 786 km de altura, vistos desde el centro de la Tierra', () => {
    expect(nadir(10).distanceTo(nadir(0))).toBeCloseTo(667.6, 0)
  })

  it('cruza el suelo de la escena a scanAlong de su centro, medido a lo largo de la traza', () => {
    for (const seconds of [-30, -6, 0, 7, 30]) {
      const ground = nadir(seconds)
      expect(scanAlong(seconds)).toBeCloseTo(ground.x * TRACK.x + ground.y * TRACK.y, 1)
    }
  })
})

describe('satelliteAttitude', () => {
  it('mantiene el MSI (−Z) hacia el centro de la Tierra y el morro (+X) hacia donde vuela', () => {
    for (const seconds of [0, 120, 600]) {
      const attitude = satelliteAttitude(seconds)
      const position = satellitePosition(seconds)
      const nadir = EARTH_CENTER.clone().sub(position).normalize()
      const heading = satellitePosition(seconds + 0.01).sub(position).normalize()
      expect(new Vector3(0, 0, -1).applyQuaternion(attitude).dot(nadir)).toBeCloseTo(1, 5)
      expect(new Vector3(1, 0, 0).applyQuaternion(attitude).dot(heading)).toBeCloseTo(1, 5)
    }
  })
})
