import {
  addProtocol,
  type Map as MapLibreMap,
  type RasterSourceSpecification,
  type StyleSpecification,
} from 'maplibre-gl'
import { Protocol, TileType } from 'pmtiles'

import { resolveAsset } from '@/api/client'
import type { Analysis } from '@/api/types'

import { footprintCenter, type LonLat, type LonLatBox, type Tile, tileAt } from './mercator'
import { addGroundLayer, BASEMAP_LAYER, uncachedArchive } from './ground'
import { IGN_SAME_FROM_ZOOM, IGN_TILES, orthoTiles, type ToneCorrection } from './orthophoto'
import { cameraBounds } from './terrain'

/** El color del mapa sin fondo: el del visor. */
const NEUTRAL_BACKGROUND = '#000000'
const PNOA_ATTRIBUTION = '© Instituto Geográfico Nacional (PNOA, CC-BY 4.0)'
/** El PMTiles de PNOA sin conexión, que sirve la API (`scripts/descargar_fondo.py`). */
const PMTILES_PATH = '/api/basemap.pmtiles'
/** El índice de las teselas bajas de la ortofoto para la URL pública: de z9 a z13, construidas
 *  reduciendo z14, con las hojas del mosaico igualadas y su borde fundido, en una carpeta por zona con su caja y su
 *  corrección de tono (`scripts/descargar_fondo.py`). */
const LOW_INDEX_PATH = `${import.meta.env.BASE_URL}fondo/zonas.json`
/** El zoom de la tesela con la que se prueba cada fondo. A z12 mide unos 7,5 km de lado: si el PMTiles la tiene,
 *  tiene la zona. Del IGN solo dice que responde. */
const PROBE_ZOOM = 12

/** Un fondo de mapa de la lista: si da la tesela de la zona y cómo se pone en el mapa. */
interface Basemap {
  /** La tesela como URL de imagen, si la da, o null; falla si no responde. */
  serves: (tile: Tile, signal: AbortSignal) => Promise<string | null>
  /** Pone sus fuentes y sus capas en el mapa, ya probado. */
  add: (map: MapLibreMap) => void
}

/** El fondo puesto: la miniatura de su zona, para el selector de fondo. */
export interface PlacedBasemap {
  /** La tesela de la zona con la que se ha probado, como URL de imagen. */
  thumbnail: string
}

/** El tipo MIME de las teselas de imagen de un PMTiles. */
const TILE_MIME: Partial<Record<TileType, string>> = {
  [TileType.Png]: 'image/png',
  [TileType.Jpeg]: 'image/jpeg',
  [TileType.Webp]: 'image/webp',
  [TileType.Avif]: 'image/avif',
}

// MapLibre lee el PMTiles con el protocolo `pmtiles://`, que es global, del archivo que le da `localPnoa`.
const protocol = new Protocol()
addProtocol('pmtiles', protocol.tile)

/** El estilo con el que nace el mapa: solo el fondo neutro. Sin capas de texto, que necesitarían glifos sin
 *  conexión. */
export function mapStyle(): StyleSpecification {
  return {
    version: 8,
    sources: {},
    layers: [{ id: 'background', type: 'background', paint: { 'background-color': NEUTRAL_BACKGROUND } }],
  }
}

/** Pone el fondo de mapa en el mapa ya cargado: el primero de la lista que da la tesela del centro de la huella,
 *  en su sitio en el suelo (`addGroundLayer`: encima del fondo neutro y del sombreado del relieve, debajo de todo lo
 *  demás), con su atribución. Prueba cada fuente por la red: las imágenes y las capas no lo esperan. Sin `basemap`
 *  entre las fuentes externas permitidas, se queda el fondo neutro, sin pedir nada. Da la miniatura del fondo puesto,
 *  o null si no ha puesto ninguno. */
export async function addBasemap(map: MapLibreMap, analysis: Analysis): Promise<PlacedBasemap | null> {
  const corners = analysis.georeference?.corners_lonlat
  if (!analysis.external_sources?.includes('basemap') || !corners) return null
  const tile = tileAt(footprintCenter(corners), PROBE_ZOOM)
  // Si el mapa se cierra a mitad (se abre otro análisis), se cancelan las pruebas y ya no se le pone nada.
  const cancel = new AbortController()
  map.once('remove', () => cancel.abort())
  for (const basemap of [localPnoa(corners), publicPnoa(corners), ignPnoa(corners)]) {
    const thumbnail = await basemap.serves(tile, cancel.signal).catch(() => null)
    if (cancel.signal.aborted) return null
    if (thumbnail) {
      basemap.add(map)
      return { thumbnail }
    }
  }
  return null
}

/** La plantilla de las teselas (`/fondo/{z}/{x}/{y}.webp`) con el origen y la carpeta del TileJSON `base`, sin
 *  pasarla por `new URL`, que escaparía `{z}`, `{x}` e `{y}`: MapLibre ya no los cambiaría. */
function absoluteTemplate(template: string, base: URL): string {
  if (/^[a-z][a-z0-9+.-]*:/i.test(template)) return template
  if (template.startsWith('/')) return `${base.origin}${template}`
  return `${base.href.replace(/[^/]*$/, '')}${template}`
}

/** Una zona del índice de las teselas bajas, lo que se usa de ella. */
interface LowZone {
  zona: string
  tiles: string[]
  minzoom: number
  maxzoom: number
  bounds: LonLatBox
  correccion?: ToneCorrection
}

/** La zona del índice de las teselas bajas cuya caja tiene `center`, con la URL del índice, de la que cuelgan sus
 *  teselas; null si la web no tiene el índice (sin conexión, o su página en su lugar) o ninguna zona lo tiene. */
async function lowZone(center: LonLat, signal: AbortSignal): Promise<{ zone: LowZone; base: URL } | null> {
  const base = new URL(LOW_INDEX_PATH, location.href)
  const response = await fetch(base, { signal })
  if (!response.ok) return null
  const index = (await response.json().catch(() => null)) as { zonas?: LowZone[] } | null
  const [lon, lat] = center
  const zone = index?.zonas?.find(({ bounds: [w, s, e, n] }) => w <= lon && lon <= e && s <= lat && lat <= n)
  return zone?.tiles?.length ? { zone, base } : null
}

/** El WMTS del IGN, limitado a la caja de la cámara alrededor de la huella (`cameraBounds`), como el PMTiles: sin
 *  caja seguía hasta el horizonte, y en 3D pedía teselas de z7 a z13 de media España. Más allá, el relieve
 *  sombreado, como sin conexión. */
function ignSource(corners: LonLat[]): RasterSourceSpecification {
  return {
    type: 'raster',
    tiles: [IGN_TILES],
    tileSize: 256,
    attribution: PNOA_ATTRIBUTION,
    bounds: cameraBounds(corners, null),
  }
}

/** La ortofoto del IGN encima de las teselas propias, en la URL pública: su fuente y su capa. */
export const IGN_LAYER = 'basemap-ign'

/** La ortofoto de la URL pública en dos fuentes, como `fuentesOrto()` de la maqueta del cliente final: debajo,
 *  siempre, las teselas propias de la zona de la huella (z9–13, reducidas de z14 con las hojas del mosaico
 *  igualadas), que MapLibre amplía más cerca; encima, el WMTS del IGN solo desde z14 (`minzoom` en su fuente, que MapLibre
 *  respeta tesela a tesela: tampoco pide las lejanas de la vista inclinada, que irían en z12–13, el mosaico de
 *  satélite), en la caja de la cámara e igualado con la corrección de tono de la zona por el protocolo `orto://`
 *  (`orthophoto.ts`). Lo que entra en la vista al girar sale al momento con la propia, que es local, y la del
 *  IGN lo afina: con una sola fuente se quedaba sin imagen, con el relieve gris, hasta que llegaba la del IGN. Sin
 *  zona para la huella, no da tesela, y queda el IGN solo. */
function publicPnoa(corners: LonLat[]): Basemap {
  let found: { zone: LowZone; base: URL } | null = null
  return {
    serves: async ([z, x, y], signal) => {
      found = await lowZone(footprintCenter(corners), signal)
      if (!found) return null
      const url = absoluteTemplate(found.zone.tiles[0]!, found.base)
        .replace('{z}', String(z))
        .replace('{x}', String(x))
        .replace('{y}', String(y))
      return (await fetch(url, { signal })).ok ? url : null
    },
    add: (map) => {
      const { zone, base } = found!
      const absolute = (template: string) => absoluteTemplate(template, base)
      // Las dos por el protocolo `orto://`, que da a cada zoom la suya: una tesela propia que falta sale vacía, sin error.
      const tiles = orthoTiles({
        ...zone,
        tiles: zone.tiles.map(absolute),
        correccion: zone.correccion && { ...zone.correccion, imagen: absolute(zone.correccion.imagen) },
      })
      map.addSource(BASEMAP_LAYER, {
        type: 'raster',
        tiles: [tiles],
        tileSize: 256,
        minzoom: zone.minzoom,
        maxzoom: zone.maxzoom,
        bounds: zone.bounds,
        attribution: PNOA_ATTRIBUTION,
      })
      map.addSource(IGN_LAYER, {
        type: 'raster',
        tiles: [tiles],
        tileSize: 256,
        minzoom: IGN_SAME_FROM_ZOOM,
        bounds: cameraBounds(corners, null),
        attribution: PNOA_ATTRIBUTION,
      })
      addGroundLayer(map, { id: BASEMAP_LAYER, type: 'raster', source: BASEMAP_LAYER })
      // Justo encima de las propias, y debajo de todo lo demás.
      const order = map.getLayersOrder()
      map.addLayer({ id: IGN_LAYER, type: 'raster', source: IGN_LAYER }, order[order.indexOf(BASEMAP_LAYER) + 1])
    },
  }
}

/** La ortofoto PNOA del PMTiles que sirve la API, sin conexión y hasta z14: más cerca, MapLibre amplía. Se
 *  pinta solo en las teselas que tocan la caja de la cámara alrededor de la huella `corners` (`cameraBounds`): el
 *  PMTiles tiene también las zonas de otras escenas, y en 3D, desde lejos, la de Niebla flotaba en el horizonte de
 *  Ávila-Madrid, a 330 km. La tesela, en una URL `data:`, que no necesita el protocolo `pmtiles://`. */
function localPnoa(corners: LonLat[]): Basemap {
  const url = new URL(PMTILES_PATH, location.href).href
  const archive = uncachedArchive(url)
  protocol.add(archive)
  return {
    add: (map) => {
      map.addSource(BASEMAP_LAYER, {
        type: 'raster',
        url: `pmtiles://${url}`,
        tileSize: 256,
        attribution: PNOA_ATTRIBUTION,
        bounds: cameraBounds(corners, null),
      })
      addGroundLayer(map, { id: BASEMAP_LAYER, type: 'raster', source: BASEMAP_LAYER })
    },
    serves: async ([z, x, y], signal) => {
      const tile = await archive.getZxy(z, x, y, signal)
      if (!tile) return null
      const mime = TILE_MIME[(await archive.getHeader()).tileType] ?? 'image/png'
      let text = ''
      for (const byte of new Uint8Array(tile.data)) text += String.fromCharCode(byte)
      return `data:${mime};base64,${btoa(text)}`
    },
  }
}

/** La ortofoto PNOA del WMTS del IGN, sola: necesita conexión. Es la de la URL pública donde no hay teselas bajas,
 *  con la otra imagen hasta z13. En la caja de la cámara (`ignSource`). */
function ignPnoa(corners: LonLat[]): Basemap {
  return {
    add: (map) => {
      map.addSource(BASEMAP_LAYER, ignSource(corners))
      addGroundLayer(map, { id: BASEMAP_LAYER, type: 'raster', source: BASEMAP_LAYER })
    },
    serves: async ([z, x, y], signal) => {
      const url = IGN_TILES.replace('{z}', String(z)).replace('{x}', String(x)).replace('{y}', String(y))
      return (await fetch(url, { signal })).ok ? url : null
    },
  }
}

// --- El fondo que se elige en «Fondo» ---------------------------------------------------------

/** Las imágenes del mapa que pueden ir de fondo, encima de la ortofoto, en el orden del selector. */
export const BACKGROUND_IMAGES = ['smoke_free', 'true_color', 'swir'] as const
export type BackgroundImage = (typeof BACKGROUND_IMAGES)[number]

/** Lo que va de fondo del mapa: la ortofoto o una imagen del mapa (`map_images`) encima de ella. */
export type Background = 'orthophoto' | BackgroundImage

/** Cómo se llama cada fondo: en `backgrounds.ts`, que el visor carga sin MapLibre. */
export { BACKGROUNDS } from './backgrounds'

export interface BackgroundOption {
  id: Background
  /** La URL de su miniatura; null mientras no se sabe. */
  thumbnail: string | null
}

/** Los fondos de un análisis: la ortofoto, si la hay, y las imágenes del mapa que trae. `orthophoto`: la miniatura de
 *  la ortofoto; `undefined` mientras se busca (está, sin miniatura) y null si no hay. */
export function backgroundOptions(
  analysis: Analysis,
  url: string,
  orthophoto: string | null | undefined,
): BackgroundOption[] {
  const images = analysis.map_images
  return [
    ...(orthophoto === null ? [] : [{ id: 'orthophoto' as const, thumbnail: orthophoto ?? null }]),
    ...BACKGROUND_IMAGES.flatMap((id) => {
      const image = images?.[id]
      return image ? [{ id, thumbnail: resolveAsset(url, image.path) }] : []
    }),
  ]
}

/** El fondo al abrir el mapa: la ortofoto, que no tapa nada con humo; sin ella, la True Color del reto. */
export function defaultBackground(options: BackgroundOption[]): Background | null {
  const ids = options.map((o) => o.id)
  return ids.includes('orthophoto') ? 'orthophoto' : ids.includes('true_color') ? 'true_color' : (ids[0] ?? null)
}
