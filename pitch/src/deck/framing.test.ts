import { MathUtils, PerspectiveCamera, Vector3 } from 'three'
import { describe, expect, it } from 'vitest'
import { applyCenter, lensToFov, upFor } from './framing'

describe('lensToFov', () => {
  it('da el FOV vertical de una focal de Blender con el sensor de 36 mm al lado mayor', () => {
    expect(lensToFov(26, 16 / 9)).toBeCloseTo(42.554, 2)
    expect(lensToFov(26, 9 / 16)).toBeCloseTo(69.39, 2)
  })
})

describe('upFor', () => {
  it('deja el cenit arriba si la cámara mira de lado y el norte si mira hacia abajo', () => {
    expect(upFor(new Vector3(0, -10, 0), new Vector3(0, 0, 0)).toArray()).toEqual([0, 0, 1])
    expect(upFor(new Vector3(0, 0, 10), new Vector3(0, 0, 0)).toArray()).toEqual([0, 1, 0])
  })
})

describe('applyCenter', () => {
  /** Una cámara en el origen que mira hacia −z, con 40° de FOV vertical, en una ventana de 16:9. */
  function camera() {
    const c = new PerspectiveCamera(40, 16 / 9, 0.1, 100)
    c.updateMatrixWorld()
    return c
  }

  it('lleva lo que mira la cámara al centro de perspectiva pedido, sin cambiar la escala de la imagen', () => {
    const c = camera()
    applyCenter(c, [0.3, 0.65])
    // el eje óptico cae al 30 % del ancho y al 65 % del alto, desde arriba a la izquierda
    const axis = new Vector3(0, 0, -10).project(c)
    expect(axis.x).toBeCloseTo(2 * 0.3 - 1, 9)
    expect(axis.y).toBeCloseTo(1 - 2 * 0.65, 9)
    // un punto 20° por encima del eje cae medio alto de pantalla (el FOV es de 40°) por encima del centro
    const above = new Vector3(0, Math.tan(MathUtils.degToRad(20)) * 10, -10).project(c)
    expect(above.y - axis.y).toBeCloseTo(1, 9)
  })

  it('sin centro, o con el del medio, la cámara queda como estaba', () => {
    const c = camera()
    const before = c.projectionMatrix.clone()
    applyCenter(c, [0.3, 0.65])
    applyCenter(c, undefined)
    expect(c.projectionMatrix.equals(before)).toBe(true)
    applyCenter(c, [0.5, 0.5])
    expect(c.projectionMatrix.equals(before)).toBe(true)
  })
})
