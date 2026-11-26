import { MercatorCoordinate } from 'maplibre-gl'
import { describe, expect, it } from 'vitest'

import {
  cameraZ,
  degreesPerPixel,
  invert,
  latOf,
  lonOf,
  mercX,
  mercY,
  mercZ,
  pointOnPlane,
  rayToRelief,
} from './projection'

describe('las coordenadas de Mercator de MapLibre', () => {
  it('son las de MapLibre, también la altura', () => {
    const at = MercatorCoordinate.fromLngLat([-4.45, 40.38], 1500)
    expect(mercX(-4.45)).toBeCloseTo(at.x, 12)
    expect(mercY(40.38)).toBeCloseTo(at.y, 12)
    expect(mercZ(1500, 40.38)).toBeCloseTo(at.z, 15)
    expect(lonOf(at.x)).toBeCloseTo(-4.45, 9)
    expect(latOf(at.y)).toBeCloseTo(40.38, 9)
  })
})

/** Una cámara en perspectiva que mira hacia abajo desde `height` (en unidades de Mercator) sobre (cx, cy), con el norte
 *  arriba: la matriz de Mercator a clip, por columnas como WebGL. */
function cameraDown(cx: number, cy: number, height: number, near: number, far: number) {
  const fovy = Math.PI / 3
  const aspect = 2
  const f = 1 / Math.tan(fovy / 2)
  // vista: x − cx, −(y − cy) (el norte arriba) y z − altura; después, la perspectiva de OpenGL
  const view = [1, 0, 0, 0, 0, -1, 0, 0, 0, 0, 1, 0, -cx, cy, -height, 1]
  const proj = [f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) / (near - far), -1, 0, 0, (2 * far * near) / (near - far), 0]
  const m = Array<number>(16).fill(0)
  for (let c = 0; c < 4; c++)
    for (let r = 0; r < 4; r++) for (let k = 0; k < 4; k++) m[c * 4 + r]! += proj[k * 4 + r]! * view[c * 4 + k]!
  /** Dónde cae un punto de la pantalla (nx, ny, de −1 a 1) en el plano de altura z: a (altura − z) de la cámara. */
  const tan = Math.tan(fovy / 2)
  const onPlane = (nx: number, ny: number, z: number) => [cx + nx * (height - z) * tan * aspect, cy - ny * (height - z) * tan]
  return { matrix: m, onPlane }
}

describe('de la pantalla al mapa', () => {
  const [cx, cy] = [mercX(-4.45), mercY(40.38)]
  const camera = cameraDown(cx, cy, 0.001, 0.0001, 0.01)
  const inverse = invert(camera.matrix)!

  it('la inversa deshace la matriz', () => {
    const m = camera.matrix
    for (let c = 0; c < 4; c++)
      for (let r = 0; r < 4; r++) {
        let sum = 0
        for (let k = 0; k < 4; k++) sum += m[k * 4 + r]! * inverse[c * 4 + k]!
        expect(sum).toBeCloseTo(c === r ? 1 : 0, 9)
      }
  })

  it('el rayo de un punto de la pantalla toca el suelo llano donde lo ve la cámara', () => {
    const [x, y, z] = rayToRelief(inverse, 0.5, -0.25, null, 0)!
    const [ex, ey] = camera.onPlane(0.5, -0.25, 0)
    expect(x).toBeCloseTo(ex!, 5)
    expect(y).toBeCloseTo(ey!, 5)
    expect(z).toBeCloseTo(0, 5)
  })

  it('con relieve, se para en la ladera: 400 m más arriba, más cerca de la cámara', () => {
    const kz = 1e-6 // de metros del relieve a unidades de Mercator: 400 m son 0,0004
    const [x, y, z] = rayToRelief(inverse, 0.5, -0.25, () => 400, kz)!
    const [ex, ey] = camera.onPlane(0.5, -0.25, 0.0004)
    expect(x).toBeCloseTo(ex!, 5)
    expect(y).toBeCloseTo(ey!, 5)
    expect(z).toBeCloseTo(0.0004, 5)
  })

  it('si el suelo queda más lejos que el plano lejano, nada', () => {
    const short = invert(cameraDown(cx, cy, 0.001, 0.0001, 0.0005).matrix)!
    expect(rayToRelief(short, 0, 0, null, 0)).toBeNull()
    expect(pointOnPlane(short, 0, 0, 0)).toBeNull()
  })

  it('el punto de la pantalla en un plano a una altura, el del viento a ~1.500 m', () => {
    const [x, y] = pointOnPlane(inverse, -0.8, 0.6, 0.0003)!
    const [ex, ey] = camera.onPlane(-0.8, 0.6, 0.0003)
    expect(x).toBeCloseTo(ex!, 9)
    expect(y).toBeCloseTo(ey!, 9)
  })

  it('la altura de la cámara: la del plano cercano, hacia atrás', () => {
    expect(cameraZ(inverse, 0.0001, 0.01)).toBeCloseTo(0.001, 9)
  })
})

describe('lo que avanza un píxel de la pantalla', () => {
  it('en grados de longitud: a zoom 10, 360° entre 512 · 2¹⁰ píxeles', () => {
    expect(degreesPerPixel(10, 5, 5)).toBeCloseTo(360 / 524288, 12)
  })

  it('a la mitad de distancia de la cámara que el nivel del mar, la mitad: el relieve o el plano de ~1.500 m', () => {
    expect(degreesPerPixel(10, 2.5, 5)).toBeCloseTo(360 / 524288 / 2, 12)
  })

  it('entre la vigésima parte y vez y media', () => {
    expect(degreesPerPixel(10, 0.01, 5)).toBeCloseTo((360 / 524288) * 0.05, 12)
    expect(degreesPerPixel(10, 50, 5)).toBeCloseTo((360 / 524288) * 1.5, 12)
  })
})
