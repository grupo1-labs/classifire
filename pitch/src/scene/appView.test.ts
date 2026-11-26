import { Matrix4, Vector3, Vector4 } from 'three'
import { describe, expect, it } from 'vitest'
import { GRID, pixelToScene } from './emsComparison'
import { APP_GROUND, appFraming, mapCamera, mapFraming, viewerImage, type Box, type MapCamera } from './appView'
import { K, RELIEF_SCALE } from './coords'
import { TERRAIN_CAMERA, mapPoint } from './mapFrame'
import { VIEWER_BOXES, fromApp } from '../testing/app'
import { onScreen } from '../testing/screen'

// La transición a la app: la vista vertical cuadra al píxel con donde el visor pinta la imagen.

describe('viewerImage', () => {
  it('es donde pinta la imagen el visor de la app (fitView de frontend/src/viewer/view.ts)', async () => {
    const { fitView } = await fromApp<{
      fitView: (grid: { width: number; height: number }, w: number, h: number) => { target: number[]; zoom: number }
    }>('viewer/view.ts')
    for (const { viewer } of VIEWER_BOXES) {
      const fitted = fitView(GRID, viewer.width, viewer.height)
      const scale = 2 ** fitted.zoom
      const image = viewerImage(viewer, GRID)
      // el centro de la caja es el centro de la imagen (target) y cada píxel mide 2^zoom
      expect(image.width).toBeCloseTo(GRID.width * scale, 6)
      expect(image.height).toBeCloseTo(GRID.height * scale, 6)
      expect(image.left + image.width / 2).toBeCloseTo(viewer.left + viewer.width / 2 - (fitted.target[0]! - GRID.width / 2) * scale, 6)
      expect(image.top + image.height / 2).toBeCloseTo(viewer.top + viewer.height / 2 - (fitted.target[1]! - GRID.height / 2) * scale, 6)
    }
  })
})

describe('appFraming', () => {
  it('pone cada esquina de la escena en la esquina de la imagen del visor, a menos de medio píxel', () => {
    for (const { viewport, viewer } of VIEWER_BOXES) {
      const image = viewerImage(viewer, GRID)
      const framing = appFraming({ viewport, viewer })
      const aspect = viewport.width / viewport.height
      for (const [col, row] of [[0, 0], [GRID.width, 0], [0, GRID.height], [GRID.width, GRID.height], [1000, 700]] as const) {
        const point = pixelToScene(col, row).setZ(APP_GROUND)
        const ndc = onScreen(framing, point, aspect)
        const x = ((ndc.x + 1) / 2) * viewport.width
        const y = ((1 - ndc.y) / 2) * viewport.height
        expect(Math.abs(x - (image.left + (col / GRID.width) * image.width))).toBeLessThan(0.5)
        expect(Math.abs(y - (image.top + (row / GRID.height) * image.height))).toBeLessThan(0.5)
      }
    }
  })
})

// Con `?transicion=3d`, la transición acaba en la vista 3D de la app: la cámara de la escena ve el suelo
// como la de MapLibre. MapLibre 6.14 (frontend/node_modules/maplibre-gl/src/geo/projection/mercator_transform.ts,
// `_calcMatrices`) pinta un punto así, en píxeles de su lienzo; aquí, en los de la ventana.
const FOV = 0.6435011087932844 // el de MapLibre por defecto, en radianes (36,87°)
const EARTH_CIRCUMFERENCE = 2 * Math.PI * 6371008.8
const mercatorX = (lon: number) => (180 + lon) / 360
const mercatorY = (lat: number) => (180 - (180 / Math.PI) * Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360))) / 360

function mapLibrePixel(camera: MapCamera, map: Box, lon: number, lat: number, elevation: number) {
  const worldSize = 512 * 2 ** camera.zoom
  const [centerLon, centerLat] = camera.center
  const pixelPerMeter = worldSize / (EARTH_CIRCUMFERENCE * Math.cos((centerLat * Math.PI) / 180))
  const cameraToCenter = (0.5 / Math.tan(FOV / 2)) * map.height
  const [near, far] = [map.height / 50, 1e7]
  const f = 1 / Math.tan(FOV / 2)
  // mat4.perspective de gl-matrix (aquí, por filas), con el ancho/alto del lienzo
  const m = new Matrix4().set(f / (map.width / map.height), 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) / (near - far), (2 * far * near) / (near - far), 0, 0, -1, 0)
  m.multiply(new Matrix4().makeScale(1, -1, 1))
    .multiply(new Matrix4().makeTranslation(0, 0, -cameraToCenter))
    .multiply(new Matrix4().makeRotationX((camera.pitch * Math.PI) / 180))
    .multiply(new Matrix4().makeRotationZ((-camera.bearing * Math.PI) / 180))
    .multiply(new Matrix4().makeTranslation(-mercatorX(centerLon) * worldSize, -mercatorY(centerLat) * worldSize, 0))
    .multiply(new Matrix4().makeScale(1, 1, pixelPerMeter))
  // el relieve, exagerado ×2,5 (frontend/src/map/terrain.ts); el centro va a 0 m
  const clip = new Vector4(mercatorX(lon) * worldSize, mercatorY(lat) * worldSize, elevation * RELIEF_SCALE, 1).applyMatrix4(m)
  return { x: map.left + ((clip.x / clip.w + 1) / 2) * map.width, y: map.top + ((1 - clip.y / clip.w) / 2) * map.height }
}

/** Las cajas del mapa de la app en 3D, medidas en Chrome, y unos puntos del suelo que se ven en ellas (lon, lat, m). */
const MAP_BOXES = [
  { viewport: { width: 1920, height: 1080 }, map: { left: 17, top: 238.140625, width: 1550, height: 792 } },
  { viewport: { width: 1366, height: 768 }, map: { left: 17, top: 279.140625, width: 996, height: 439 } },
  { viewport: { width: 1024, height: 768 }, map: { left: 17, top: 327.140625, width: 654, height: 391 } },
]
const GROUND = [
  [-4.47, 40.355, 0],
  [-4.62, 40.42, 1450],
  [-4.33, 40.34, 520],
  [-4.55, 40.3, 800],
  [-4.4, 40.47, 1200],
] as const

describe('mapFraming', () => {
  it('ve cada punto del suelo en el píxel en que lo pinta MapLibre, con cualquier cámara y caja del mapa', () => {
    // MapLibre exagera el relieve a la escala de la latitud del centro de su cámara: la de TERRAIN_CAMERA, como la escena
    const lat = TERRAIN_CAMERA.center[1]
    const cameras: MapCamera[] = [
      ...MAP_BOXES.map(({ map }) => mapCamera(map.height)),
      { center: [-4.5, lat], zoom: 10.2, pitch: 0, bearing: 0 },
      { center: [-4.42, lat], zoom: 11.1, pitch: 70, bearing: 25 },
      { center: [-4.55, lat], zoom: 10.6, pitch: 35, bearing: -40 },
    ]
    for (const { viewport, map } of MAP_BOXES) {
      for (const camera of cameras) {
        const framing = mapFraming({ viewport, map, camera })
        for (const [lon, lat, elevation] of GROUND) {
          const expected = mapLibrePixel(camera, map, lon, lat, elevation)
          const [x, y] = mapPoint(lon, lat)
          const ndc = onScreen(framing, new Vector3(x, y, elevation * RELIEF_SCALE * K), viewport.width / viewport.height)
          if (ndc.z >= 1) continue // detrás de la cámara (no pasa con estas cámaras)
          expect(Math.abs(((ndc.x + 1) / 2) * viewport.width - expected.x)).toBeLessThan(0.05)
          expect(Math.abs(((1 - ndc.y) / 2) * viewport.height - expected.y)).toBeLessThan(0.05)
        }
      }
    }
  })

  it('la cámara que se manda a la app queda a la misma distancia del centro con cualquier alto de mapa', () => {
    for (const { map } of MAP_BOXES) {
      const camera = mapCamera(map.height)
      expect(camera.center).toEqual(TERRAIN_CAMERA.center)
      expect(camera.pitch).toBe(TERRAIN_CAMERA.pitch)
      expect(camera.bearing).toBe(TERRAIN_CAMERA.bearing)
      const pixelPerMeter = (512 * 2 ** camera.zoom) / (EARTH_CIRCUMFERENCE * Math.cos((camera.center[1] * Math.PI) / 180))
      expect(((0.5 / Math.tan(FOV / 2)) * map.height) / pixelPerMeter).toBeCloseTo(TERRAIN_CAMERA.distance, 6)
    }
  })
})
