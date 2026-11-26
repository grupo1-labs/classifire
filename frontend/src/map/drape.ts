import { type Deck, type Layer, type PickingInfo, WebMercatorViewport } from '@deck.gl/core'
import type { MapboxOverlay } from '@deck.gl/mapbox'
import type { CustomLayerInterface, CustomTerrainRenderInput, Map as MapLibreMap } from 'maplibre-gl'

import type { LevelGroup, Zone } from '@/viewer/layers'

import { type LonLat, type LonLatBox, ringBox, type Tile, tileBox, tileCenter } from './mercator'

// Nuestras capas de deck.gl sobre el relieve de la vista 3D: se pintan dentro de las teselas del relieve y,
// como deck.gl las ve sobre el plano del mar, el tooltip busca las zonas en el punto del relieve. Usa código interno
// de deck.gl 9.4 y de MapLibre 6.14, marcado, para mirarlo al cambiar de versión.

/** deck.gl 9.4 lee la cámara de `map.transform`, que MapLibre 6 guarda ahora en `map._camera.transform`: sin esto,
 *  con el relieve puesto, deck.gl falla en cada fotograma. Es código interno de los dos. */
export function exposeTransform(map: MapLibreMap): void {
  if ('transform' in map) return
  Object.defineProperty(map, 'transform', {
    get: () => (map as unknown as { _camera: { transform: unknown } })._camera.transform,
  })
}

/** Una capa de MapLibre escondida que marca dónde van las capas de deck.gl: deck.gl 9.4, intercalado, pone sus
 *  capas en un grupo justo debajo de la capa de su `beforeId` y lo vuelve a poner ahí con cada cambio del estilo. Sin
 *  `beforeId`, su grupo iba el último, encima de todo: también del frente activo y de las marcas. Lo que va debajo del
 *  fuego activo y el humo se pone antes de ella; lo que va encima, después. */
export const DECK_ANCHOR = 'deck-anchor'
/** La capa de MapLibre en la que deck.gl pinta sus capas: justo debajo de `DECK_ANCHOR`. */
export const DECK_GROUP = `deck-layer-group-before:${DECK_ANCHOR}`

/** Las capas de deck.gl del mapa, en su sitio de la pila de MapLibre: debajo de `DECK_ANCHOR`, que tiene que estar ya
 *  en el mapa. `beforeId` es una prop de las capas de deck.gl intercalado que el tipo de `Layer` no lleva. */
export function anchored(layers: Layer[]): Layer[] {
  return layers.map((layer) => layer.clone({ beforeId: DECK_ANCHOR } as Partial<Layer['props']>))
}
/** El mundo de deck.gl mide 512 px a zoom 0. */
const DECK_WORLD_PX = 512

/** Pega al relieve las capas de deck.gl del mapa. Con el relieve puesto, MapLibre pinta cada tesela del relieve con lo
 *  que va encima y la tiende sobre él (`renderToTerrainTile`, de MapLibre 6.14). Aquí, deck.gl pinta sus capas en esa
 *  tesela, vista desde arriba. Sin relieve, las pinta encima del mapa, como siempre. Va cada vez que cambian las
 *  capas: `revision` cambia y MapLibre vuelve a pintar las teselas. Usa código interno de deck.gl 9.4: su `Deck` y
 *  su capa de MapLibre (`_drawLayers`). */
export function drapeDeckLayers(map: MapLibreMap, overlay: MapboxOverlay, revision: number): void {
  const group = (map.getLayer(DECK_GROUP) as unknown as { implementation?: CustomLayerInterface } | undefined)
    ?.implementation
  const deck = (overlay as unknown as { _deck?: Deck })._deck
  if (!group || !deck) return
  group.terrainTileRevision = revision
  group.renderToTerrainTile ??= (gl, tile) => drawTile(deck, gl, tile)
  map.triggerRepaint()
}

/** La vista de deck.gl de una tesela de `width` × `height` px: desde arriba, con su esquina noroeste arriba a la
 *  izquierda y la sureste abajo a la derecha. */
export function tileViewport(tile: Tile, width: number, height: number) {
  const [longitude, latitude] = tileCenter(tile)
  return new WebMercatorViewport({ width, height, longitude, latitude, zoom: tile[0] + Math.log2(width / DECK_WORLD_PX) })
}

/** Si una capa de deck.gl pinta algo en una tesela: si su caja toca la de la tesela con un margen de 1/32 de su lado y
 *  al menos 0,003° (~250 m), para que una línea ancha cuyo trazo va por la tesela de al lado también se pinte en esta
 *  (el borde difuso del área quemada mide dos píxeles de la imagen, hasta ~140 m). Una capa sin caja se pinta. */
export function drawsOnTile(layer: Layer, tile: Tile): boolean {
  const bounds = layerBounds(layer)
  if (!bounds) return true
  const [west, south, east, north] = tileBox(tile)
  const pad = Math.max((east - west) / 32, 0.003)
  return bounds[0] <= east + pad && west - pad <= bounds[2] && bounds[1] <= north + pad && south - pad <= bounds[3]
}

/** Las cajas de las capas, una vez por capa: deck.gl rehace las capas cuando cambian sus datos. */
const BOUNDS = new WeakMap<Layer, LonLatBox | null>()

/** La caja en lon/lat de lo que pinta una capa: la de sus subcapas, o null si alguna no la sabe (aún sin datos). Una
 *  capa compuesta sin subcapas no pinta nada: su caja está vacía. */
function layerBounds(layer: Layer): LonLatBox | null {
  if (BOUNDS.has(layer)) return BOUNDS.get(layer)!
  const parts = layer.isComposite
    ? (layer as unknown as { getSubLayers(): Layer[] }).getSubLayers().map(layerBounds)
    : [primitiveBounds(layer)]
  let box: LonLatBox | null = [Infinity, Infinity, -Infinity, -Infinity]
  for (const part of parts) {
    if (!part) {
      box = null
      break
    }
    box = [Math.min(box[0], part[0]), Math.min(box[1], part[1]), Math.max(box[2], part[2]), Math.max(box[3], part[3])]
  }
  BOUNDS.set(layer, box)
  return box
}

function primitiveBounds(layer: Layer): LonLatBox | null {
  const bounds = layer.getBounds() as [number[], number[]] | null | undefined
  if (!bounds) return null
  const [[west, south], [east, north]] = bounds
  return [west!, south!, east!, north!]
}

/** El dispositivo de luma.gl de deck.gl y lo que hace falta de él. */
interface DeckDevice {
  createFramebuffer(props: { handle: WebGLFramebuffer; width: number; height: number }): DeckFramebuffer
}
type DeckFramebuffer = { width: number; height: number }

/** Los framebuffers de MapLibre, envueltos para deck.gl una vez: MapLibre los reutiliza de tesela en tesela. */
const WRAPPED = new WeakMap<WebGLFramebuffer, DeckFramebuffer>()

function drawTile(deck: Deck, gl: WebGL2RenderingContext, { tileID, width, height }: CustomTerrainRenderInput) {
  const handle = gl.getParameter(gl.FRAMEBUFFER_BINDING) as WebGLFramebuffer | null
  const device = (deck as unknown as { device: DeckDevice | null }).device
  if (!handle || !device || !deck.isInitialized) return
  let target = WRAPPED.get(handle)
  if (target?.width !== width || target.height !== height) {
    target = device.createFramebuffer({ handle, width, height })
    WRAPPED.set(handle, target)
  }
  const { z, x, y } = tileID.canonical
  const tile: Tile = [z, x, y]
  deck._drawLayers('terrain-tile', {
    viewports: [tileViewport(tile, width, height)],
    target: target as never,
    clearCanvas: false,
    clearStack: true,
    // Solo las capas que tocan la tesela: deck.gl pinta todos sus datos en cada una, ~50 µs por subcapa.
    layerFilter: ({ layer }) => drawsOnTile(layer, tile),
    // Un píxel de la tesela es un píxel, sin la escala de la pantalla.
    ...({ shaderModuleProps: { project: { devicePixelRatio: 1 } } } as object),
  })
}

/** Una zona bajo el puntero: por dentro (`face`) o solo cerca de su borde. */
export interface ZoneHit {
  zone: Zone
  face: boolean
}

/** Las cajas de las zonas, una vez por zona. */
const ZONE_BOXES = new WeakMap<Zone, LonLatBox>()

function zoneBox(zone: Zone): LonLatBox {
  let box = ZONE_BOXES.get(zone)
  if (!box) ZONE_BOXES.set(zone, (box = ringBox(zone.polygon[0] ?? [])))
  return box
}

const M_PER_DEGREE = 111320

/** Las zonas que hay bajo un punto del relieve, de arriba abajo, como las da el picking de deck.gl en 2D: en 3D deck.gl
 *  ve sus capas sobre el plano del mar y no sobre el relieve, así que se miran sus polígonos en lon/lat. Las que tienen
 *  el punto dentro (contando los agujeros) y, si no, las que tienen el borde a menos de `toleranceM` metros: así se toca
 *  un trozo de fuego más pequeño que un píxel. Solo de los grupos que se ven. */
export function zonesAt(groups: LevelGroup[], [lon, lat]: LonLat, toleranceM: number): ZoneHit[] {
  const mPerLon = M_PER_DEGREE * Math.cos((lat * Math.PI) / 180)
  const dLon = toleranceM / mPerLon
  const dLat = toleranceM / M_PER_DEGREE
  const hits: ZoneHit[] = []
  for (const group of [...groups].reverse()) {
    if (!group.visible) continue
    for (const zone of group.zones) {
      const [west, south, east, north] = zoneBox(zone)
      if (lon < west - dLon || lon > east + dLon || lat < south - dLat || lat > north + dLat) continue
      let inside = false
      let nearest = Infinity
      for (const ring of zone.polygon) {
        for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
          const [x1, y1] = ring[j]!
          const [x2, y2] = ring[i]!
          if (y1 > lat !== y2 > lat && lon < x1 + ((lat - y1) / (y2 - y1)) * (x2 - x1)) inside = !inside
          nearest = Math.min(nearest, segmentDistance([(x1 - lon) * mPerLon, (y1 - lat) * M_PER_DEGREE], [
            (x2 - lon) * mPerLon,
            (y2 - lat) * M_PER_DEGREE,
          ]))
        }
      }
      if (inside) hits.push({ zone, face: true })
      else if (nearest <= toleranceM) hits.push({ zone, face: false })
    }
  }
  return hits
}

/** La distancia del origen al segmento de `a` a `b`, en un plano. */
function segmentDistance([ax, ay]: [number, number], [bx, by]: [number, number]): number {
  const [dx, dy] = [bx - ax, by - ay]
  const t = dx || dy ? Math.max(0, Math.min(1, -(ax * dx + ay * dy) / (dx * dx + dy * dy))) : 0
  return Math.hypot(ax + t * dx, ay + t * dy)
}

/** Las zonas bajo el punto (x, y) de la pantalla en la vista 3D, como las da el picking de deck.gl a `useZoneHover`:
 *  las del punto del relieve (`unproject` lo tiene en cuenta), con 3 px de margen. */
export function pickOnTerrain(map: MapLibreMap, groups: LevelGroup[], x: number, y: number): PickingInfo[] {
  const at = map.unproject([x, y])
  const tolerance = at.distanceTo(map.unproject([x + 3, y]))
  return zonesAt(groups, [at.lng, at.lat], tolerance).map(
    ({ zone, face }) => ({ object: zone, sourceLayer: { id: face ? 'zone' : 'zone-stroke' } }) as unknown as PickingInfo,
  )
}
