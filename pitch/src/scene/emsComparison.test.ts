import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import type { Analysis } from './analysisLayers'
import { burnedArea, pixelToScene, type EmsPerimeter } from './emsComparison'
import type { MultiPolygon } from './mapStyle'

const ems = JSON.parse(readFileSync(new URL('../../public/ems-26jul.json', import.meta.url), 'utf8')) as EmsPerimeter
const analysis = JSON.parse(readFileSync(new URL('../../public/analisis-26jul.json', import.meta.url), 'utf8')) as Analysis

/** Superficie en hectáreas de un MultiPolygon en píxeles de 20 m (cada píxel son 0,04 ha). */
function hectares(polygons: MultiPolygon): number {
  const ring = (points: [number, number][]) =>
    Math.abs(points.reduce((sum, [x, y], i) => {
      const [nx, ny] = points[(i + 1) % points.length]!
      return sum + x * ny - nx * y
    }, 0)) / 2
  return polygons.reduce((sum, [outer, ...holes]) => sum + ring(outer!) - holes.reduce((s, h) => s + ring(h), 0), 0) * 0.04
}

describe('pixelToScene', () => {
  it('lleva los píxeles de 20 m de la escena de la app a la escena 3D, con el centro en el origen y el norte en +Y', () => {
    expect(pixelToScene(1932, 1282).toArray()).toEqual([0, 0, 0])
    // la esquina noroeste: 38,64 km al oeste y 25,64 km al norte del centro, a 1:100
    const corner = pixelToScene(0, 0)
    expect(corner.x).toBeCloseTo(-386.4)
    expect(corner.y).toBeCloseTo(256.4)
  })
})

describe('burnedArea', () => {
  it('lee nuestra área quemada del análisis de la escena (el del par oficial, 26 jul), con su nivel probable', () => {
    // por nivel, no por trozo: al volver a precalcular, un nivel puede venir en varios trozos o faltar uno
    const levels = burnedArea(analysis)
    for (const { level } of levels) expect(['high', 'nominal', 'low']).toContain(level)
    const probable = levels.filter((l) => l.level === 'high').flatMap((l) => l.polygons)
    expect(probable.length).toBeGreaterThan(100)
  })

  it('no da nada si el análisis no trae área quemada', () => {
    expect(burnedArea({ layers: [{ kind: 'active_fire', contours: null }] })).toEqual([])
  })
})

describe('el perímetro de Copernicus EMS preparado (public/ems-26jul.json)', () => {
  it('va en píxeles de la rejilla de la escena, como los contornos del análisis', () => {
    for (const polygons of [ems.burned, ems.mapped]) {
      const points = polygons.flat(2)
      expect(points.length).toBeGreaterThan(3) // la zona cartografiada del 26 jul son las cajas de EMS: 53 vértices
      for (const [x, y] of points) {
        expect(x).toBeGreaterThanOrEqual(0)
        expect(x).toBeLessThanOrEqual(3864)
        expect(y).toBeGreaterThanOrEqual(0)
        expect(y).toBeLessThanOrEqual(2564)
      }
    }
  })

  it('encierra las 29.837 ha quemadas de EMS del 26 jul (AOI02 y AOI03, MONIT02), más los huecos pequeños que se cierran para dibujarlo', () => {
    // las de sus estadísticas por uso del suelo (activacion.json): 2.601,2 + 27.235,8 ha
    const area = hectares(ems.burned)
    expect(area).toBeGreaterThan(29837)
    expect(area).toBeLessThan(29837 * 1.25)
  })

  it('cabe en la zona que cartografió EMS, que es más grande', () => {
    expect(hectares(ems.mapped)).toBeGreaterThan(hectares(ems.burned))
  })
})
