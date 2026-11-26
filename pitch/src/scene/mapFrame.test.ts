import { Mesh, MeshBasicMaterial, Vector3 } from 'three'
import { describe, expect, it } from 'vitest'
import { EARTH_RADIUS, K } from './coords'
import { flatteningPlane } from './ground'
import { TERRAIN_CAMERA, lonLatOf, mapPoint, toMapShape, withMapShape } from './mapFrame'

// La vista 3D de la app en la escena: la escena va en la cuadrícula UTM 30N de la imagen y MapLibre, en
// Web Mercator.

describe('lonLatOf', () => {
  it('da los grados de un punto de la escena como pyproj (EPSG:32630 → EPSG:4326), a menos de 1 cm', () => {
    // [x, y] de la escena (unidades de 100 m desde su centro, UTM 372 540 E, 4 470 560 N) y lo que da pyproj
    const reference = [
      [0, 0, -4.501447728, 40.375883808],
      [386.4, 256.4, -4.049960001, 40.611850357],
      [-386.4, -256.4, -4.949755643, 40.138213745],
      [-386.4, 256.4, -4.963112049, 40.599936978],
      [-1540, 1150, -6.365433862, 41.372352849],
      [1460, -1250, -2.785105781, 39.259173604],
      [150, -40, -4.324094005, 40.342015443],
    ] as const
    for (const [x, y, lon, lat] of reference) {
      const [gotLon, gotLat] = lonLatOf(x, y)
      // 1e-7° son ~1 cm
      expect(Math.abs(gotLon - lon)).toBeLessThan(1e-7)
      expect(Math.abs(gotLat - lat)).toBeLessThan(1e-7)
    }
  })
})

describe('withMapShape y toMapShape', () => {
  // un trozo de suelo de 2 × 1 km alrededor del punto (150, −40) de la escena, con un relieve inclinado
  const heightAt = (x: number, y: number) => 8 + 0.02 * x - 0.01 * y
  function ground() {
    const geometry = withMapShape(flatteningPlane(20, 10, 150, -40, 1.5, 5, heightAt), heightAt)
    return new Mesh(geometry, new MeshBasicMaterial())
  }

  it('lleva cada vértice a su sitio en Web Mercator, a la altura de su relieve, sin la curvatura ni lo que se levanta', () => {
    const mesh = ground()
    toMapShape(mesh, 1)
    const base = mesh.geometry.attributes.position!
    const at = new Vector3()
    for (let i = 0; i < base.count; i++) {
      const [x, y] = [base.getX(i), base.getY(i)]
      mesh.getVertexPosition(i, at)
      const [mx, my] = mapPoint(...lonLatOf(x, y))
      expect(at.x).toBeCloseTo(mx, 4)
      expect(at.y).toBeCloseTo(my, 4)
      expect(at.z).toBeCloseTo(heightAt(x, y), 4)
    }
  })

  it('el punto (150, −40) de la escena cae donde MapLibre pone sus grados (los de pyproj), a 1 cm', () => {
    const mesh = ground()
    toMapShape(mesh, 1)
    const base = mesh.geometry.attributes.position!
    const i = Array.from({ length: base.count }, (_, k) => k).find((k) => base.getX(k) === 150 && base.getY(k) === -40)!
    const at = mesh.getVertexPosition(i, new Vector3())
    // Web Mercator de MapLibre, a la escala de la latitud de TERRAIN_CAMERA, desde el centro de la escena (pyproj)
    const mercator = (lon: number, lat: number) => [(180 + lon) / 360, (180 - (180 / Math.PI) * Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360))) / 360]
    const scale = 2 * Math.PI * 6371008.8 * Math.cos((TERRAIN_CAMERA.center[1] * Math.PI) / 180) * K
    const [ox, oy] = mercator(-4.501447728, 40.375883808)
    const [px, py] = mercator(-4.324094005, 40.342015443)
    expect(Math.abs(at.x - (px! - ox!) * scale)).toBeLessThan(1e-4)
    expect(Math.abs(at.y + (py! - oy!) * scale)).toBeLessThan(1e-4)
  })

  it('sin la forma de la vista 3D, el suelo queda como estaba: con su relieve, su curvatura y lo que se levanta', () => {
    const mesh = ground()
    toMapShape(mesh, 0)
    const base = mesh.geometry.attributes.position!
    const at = new Vector3()
    for (let i = 0; i < base.count; i += 7) {
      mesh.getVertexPosition(i, at)
      const [x, y] = [base.getX(i), base.getY(i)]
      expect(at.toArray()).toEqual([x, y, base.getZ(i)])
      expect(base.getZ(i)).toBeCloseTo(1.5 - (EARTH_RADIUS - Math.sqrt(EARTH_RADIUS ** 2 - x * x - y * y)) + heightAt(x, y), 6)
    }
  })
})
