import type { Framing } from '../deck/framing'
import { K } from './coords'
import { GRID } from './emsComparison'
import { MAP_SCALE, TERRAIN_CAMERA, mapPoint } from './mapFrame'

// La transición a la app: la escena se aplana y la cámara se pone en vertical justo donde
// el visor de la app pinta la imagen, para que al fundirse con ella no se note el cambio.

/** Una caja en píxeles CSS de la ventana, desde la esquina de arriba a la izquierda. */
export interface Box {
  left: number
  top: number
  width: number
  height: number
}

/** Lo que se mide de la app: la ventana y la caja del visor (sin su borde), donde deck.gl pinta. */
export interface AppView {
  viewport: { width: number; height: number }
  viewer: Box
}

/** A qué altura queda el suelo de la escena cuando se aplana (el `lift` de `Terrain`). */
export const APP_GROUND = 1.5

/** La focal del encuadre de la app, la de las demás vistas en vertical. */
const APP_LENS = 35

/**
 * Dónde pinta la imagen el visor de la app al abrirla, como `fitView` (frontend/src/viewer/view.ts): centrada
 * en la caja y encajada con un 5 % de margen.
 */
export function viewerImage(viewer: Box, grid: { width: number; height: number }): Box {
  const scale = Math.min(viewer.width / grid.width, viewer.height / grid.height) * 0.95
  const width = grid.width * scale
  const height = grid.height * scale
  return {
    left: viewer.left + (viewer.width - width) / 2,
    top: viewer.top + (viewer.height - height) / 2,
    width,
    height,
  }
}

/**
 * El encuadre en vertical, con el norte arriba, que deja la escena aplanada (a `APP_GROUND`) justo sobre la
 * imagen del visor de la app. Con la focal de Blender, el sensor de 36 mm cubre el lado mayor de la ventana:
 * a la distancia `d`, ese lado ve `36·d/lens` unidades.
 */
export function appFraming({ viewport, viewer }: AppView): Framing {
  const image = viewerImage(viewer, GRID)
  const sceneWidth = GRID.width * GRID.pixel * K
  const pixelsPerUnit = image.width / sceneWidth
  const distance = (Math.max(viewport.width, viewport.height) * APP_LENS) / (36 * pixelsPerUnit)
  // el centro de la escena (el origen) cae en el centro de la imagen, desplazado del centro de la ventana
  const x = -(image.left + image.width / 2 - viewport.width / 2) / pixelsPerUnit
  const y = (image.top + image.height / 2 - viewport.height / 2) / pixelsPerUnit
  return { position: [x, y, APP_GROUND + distance], target: [x, y, APP_GROUND], lens: APP_LENS }
}

// Por defecto, la transición acaba en la vista 3D de la app: la cámara de la escena termina con
// la pose de la de MapLibre en su mapa (centro, distancia, inclinación, rumbo y campo de visión), y a la app se le
// manda esa cámara por su gancho (frontend/src/map/cameraMessage.ts).

/** Una cámara de MapLibre, como la manda la presentación a la app: centro (lon, lat), zoom, inclinación y rumbo. */
export interface MapCamera {
  center: readonly [lon: number, lat: number]
  zoom: number
  pitch: number
  bearing: number
}

/** Lo que se sabe de la app en la vista 3D: la ventana, la caja de su mapa (el lienzo de MapLibre) y la cámara que
 *  se le ha mandado. */
export interface AppMap {
  viewport: { width: number; height: number }
  map: Box
  camera: MapCamera
}

/** El campo de visión vertical de MapLibre, el de por defecto (la app no lo cambia), en radianes. */
const MAP_FOV = 0.6435011087932844
/** El lado de una tesela de MapLibre: el mundo mide `TILE_SIZE · 2^zoom` píxeles. */
const TILE_SIZE = 512

/** La distancia de la cámara de MapLibre a su centro, en píxeles de pantalla: la focal de su perspectiva. */
const focalPixels = (mapHeight: number) => (0.5 / Math.tan(MAP_FOV / 2)) * mapHeight

/**
 * La cámara de `TERRAIN_CAMERA` para la app, con un mapa de `mapHeight` píxeles de alto: el zoom deja la cámara a
 * `TERRAIN_CAMERA.distance` metros del centro, así que en cualquier pantalla se ve el mismo trozo de suelo de arriba abajo.
 */
export function mapCamera(mapHeight: number): MapCamera {
  const metersPerWorldPixel = MAP_SCALE / K / TILE_SIZE
  const zoom = Math.log2((focalPixels(mapHeight) * metersPerWorldPixel) / TERRAIN_CAMERA.distance)
  return { center: TERRAIN_CAMERA.center, zoom, pitch: TERRAIN_CAMERA.pitch, bearing: TERRAIN_CAMERA.bearing }
}

/**
 * El encuadre de la escena que ve lo mismo que MapLibre con `camera` en la caja `map` de la ventana, con el suelo en el
 * marco de la vista 3D (`mapShape`): la cámara a la misma distancia del centro, con la misma inclinación y el mismo
 * rumbo, la focal de su campo de visión y el centro de la perspectiva en el del mapa. Cuadra con una cámara centrada a
 * la latitud de `TERRAIN_CAMERA`, la de la escala del relieve.
 */
export function mapFraming({ viewport, map, camera }: AppMap): Framing {
  const focal = focalPixels(map.height)
  const distance = focal * (MAP_SCALE / (TILE_SIZE * 2 ** camera.zoom))
  const pitch = (camera.pitch * Math.PI) / 180
  const bearing = (camera.bearing * Math.PI) / 180
  const [x, y] = mapPoint(...camera.center)
  // la cámara queda detrás del centro, mirando hacia el rumbo, y lo de arriba de la pantalla es ese rumbo, inclinado
  const back = Math.sin(pitch) * distance
  return {
    position: [x - back * Math.sin(bearing), y - back * Math.cos(bearing), Math.cos(pitch) * distance],
    target: [x, y, 0],
    up: [Math.sin(bearing) * Math.cos(pitch), Math.cos(bearing) * Math.cos(pitch), Math.sin(pitch)],
    lens: (36 * focal) / Math.max(viewport.width, viewport.height),
    center: [(map.left + map.width / 2) / viewport.width, (map.top + map.height / 2) / viewport.height],
  }
}
