import { MathUtils, Vector3 } from 'three'
import { describe, expect, it } from 'vitest'
import { SCENE } from './coords'
import { celestialToSceneMatrix, sceneToCelestial, siderealAngle, starColor } from './sky'

/** Una fecha con valores conocidos: la pasada del 24 jul (la escena es ahora la del 26, `PASS_TIME`). */
const JULY_24 = Date.UTC(2026, 6, 24, 11, 20)

/** Una dirección del cielo (AR y Dec en grados) llevada a la escena. */
function toScene(ra: number, dec: number): Vector3 {
  const a = MathUtils.degToRad(ra)
  const d = MathUtils.degToRad(dec)
  return new Vector3(Math.cos(d) * Math.cos(a), Math.cos(d) * Math.sin(a), Math.sin(d)).applyMatrix3(celestialToSceneMatrix(JULY_24))
}

describe('siderealAngle', () => {
  it('vale lo de la fórmula de la IAU en J2000.0 y en la pasada del 24 jul (11:20 UTC)', () => {
    expect(siderealAngle(Date.UTC(2000, 0, 1, 12))).toBeCloseTo(280.461, 2)
    expect(siderealAngle(Date.UTC(2026, 6, 24, 11, 20))).toBeCloseTo(112.2, 1)
  })
})

describe('celestialToSceneMatrix', () => {
  it('deja el polo celeste al norte, a una altura igual a la latitud', () => {
    const pole = toScene(0, 90)
    expect(pole.x).toBeCloseTo(0, 6)
    expect(Math.asin(pole.z) * (180 / Math.PI)).toBeCloseTo(SCENE.lat, 4)
    expect(pole.y).toBeGreaterThan(0)
  })
})

describe('sceneToCelestial', () => {
  it('deshace celestialToSceneMatrix: Sirio vuelve a su ascensión recta y su declinación', () => {
    const sky = toScene(101.287, -16.716).applyMatrix3(sceneToCelestial(JULY_24))
    expect(((Math.atan2(sky.y, sky.x) * 180) / Math.PI + 360) % 360).toBeCloseTo(101.287, 3)
    expect((Math.asin(sky.z) * 180) / Math.PI).toBeCloseTo(-16.716, 3)
  })
})

describe('starColor', () => {
  it('pinta azuladas las estrellas calientes y anaranjadas las frías', () => {
    const hot = starColor(-0.2)
    const cold = starColor(1.6)
    expect(hot.b).toBeGreaterThan(hot.r)
    expect(cold.r).toBeGreaterThan(cold.b)
  })
})
