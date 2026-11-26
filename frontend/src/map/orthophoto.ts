import { addProtocol, type AddProtocolAction } from 'maplibre-gl'

import { type LonLatBox, type Tile, tileBox } from './mercator'

// La ortofoto de la URL pública en una sola fuente, con el protocolo `orto://<zona>/{z}/{x}/{y}`: hasta z13,
// las teselas propias de la zona, reducidas de z14 y con las hojas del mosaico igualadas con Sentinel-2; desde
// z14, las del WMTS del IGN, igualadas aquí con la misma corrección de tono. Con dos fuentes repartidas por el zoom del
// mapa, en z14 volvían los cuadrados de las hojas y el tono cambiaba de golpe; y en 3D, con la cámara
// inclinada, MapLibre pide a cada tesela su propio zoom: desde el zoom 14 del mapa, el IGN pedía lo lejano en z12–13,
// que es otra imagen (el mosaico de satélite, más claro). Lo midió la maqueta del cliente final (5aed19cf).

/** El protocolo de las teselas de la ortofoto pública. */
export const ORTHO_PROTOCOL = 'orto'
/** La ortofoto PNOA en el WMTS del IGN, en XYZ: TILEROW es la y, y TILECOL, la x. */
export const IGN_TILES =
  'https://www.ign.es/wmts/pnoa-ma?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=OI.OrthoimageCoverage' +
  '&STYLE=default&TILEMATRIXSET=GoogleMapsCompatible&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}&FORMAT=image/jpeg'
/** Desde este zoom, el WMTS del IGN es la ortofoto PNOA; por debajo da otra imagen, más clara y saturada. */
export const IGN_SAME_FROM_ZOOM = 14

/** La corrección de tono de una zona, como la apunta `zonas.json` (`campo_web` de `scripts/descargar_fondo.py`): una
 *  imagen RGB (WebP) en la malla de las teselas de `z`, de `px` × `px` píxeles por tesela desde la (`x0`, `y0`). Cada
 *  nivel es `escala` de corrección, en logaritmo, por canal, y 128 es ninguna. */
export interface ToneCorrection {
  imagen: string
  z: number
  x0: number
  y0: number
  px: number
  escala: number
}

/** Una zona de las teselas propias, con sus plantillas y su corrección ya en URL absolutas. */
export interface OrthoZone {
  zona: string
  tiles: string[]
  minzoom: number
  maxzoom: number
  bounds: LonLatBox
  correccion?: ToneCorrection
}

/** La corrección de tono ya leída: los píxeles RGBA de su PNG y su malla. */
export interface ToneField {
  data: Uint8ClampedArray
  width: number
  height: number
  z: number
  x0: number
  y0: number
  px: number
  scale: number
}

/** Las zonas apuntadas, por su nombre, con su corrección, que se lee una vez. */
const zones = new Map<string, { zone: OrthoZone; field: Promise<ToneField | null> | null }>()

/** Apunta la zona para el protocolo y da la plantilla de sus teselas. Empieza a leer su corrección, que así suele estar
 *  antes de la primera tesela de z14. */
export function orthoTiles(zone: OrthoZone): string {
  zones.set(zone.zona, { zone, field: zone.correccion ? loadField(zone.correccion) : null })
  return `${ORTHO_PROTOCOL}://${zone.zona}/{z}/{x}/{y}`
}

/** La URL de la tesela de la ortofoto de `zone`: hasta z13, la propia, si la caja de la zona la toca y está entre sus
 *  zooms (si no, null); desde z14, la del IGN. */
export function orthoTileUrl(zone: OrthoZone, z: number, x: number, y: number): string | null {
  const fill = (template: string) =>
    template.replace('{z}', String(z)).replace('{x}', String(x)).replace('{y}', String(y))
  if (z >= IGN_SAME_FROM_ZOOM) return fill(IGN_TILES)
  const [west, south, east, north] = tileBox([z, x, y])
  const [w, s, e, n] = zone.bounds
  if (z < zone.minzoom || z > zone.maxzoom || east < w || west > e || north < s || south > n) return null
  return fill(zone.tiles[0]!)
}

/** El protocolo `orto://`: la tesela de su zona por su zoom (`orthoTileUrl`). Sin tesela propia (fuera de la zona, o
 *  la web no la tiene), vacía: MapLibre la deja sin pintar, sin error. La del IGN, igualada con la corrección de la zona;
 *  sin ella, o si no se puede aplicar, tal cual: la ortofoto no se queda sin imagen. */
export const orthoTile: AddProtocolAction = async ({ url }, { signal }) => {
  const [, name, ...zxy] = /^orto:\/\/([^/]+)\/(\d+)\/(\d+)\/(\d+)$/.exec(url) ?? []
  const entry = name ? zones.get(name) : undefined
  if (!entry) throw new Error(`La ortofoto no tiene la zona de ${url}`)
  const tile = zxy.map(Number) as Tile
  const own = tile[0] < IGN_SAME_FROM_ZOOM
  const source = orthoTileUrl(entry.zone, ...tile)
  if (!source) return { data: new ArrayBuffer(0) }
  const response = await fetch(source, { signal })
  // La web, sin la tesela, da 404 o su página (como Vercel): no es una imagen.
  const image = response.ok && (response.headers.get('Content-Type') ?? '').startsWith('image/')
  if (own && !image) return { data: new ArrayBuffer(0) }
  if (!response.ok) throw new Error(`El IGN no da la tesela ${tile.join('/')}: ${response.status}`)
  const bytes = await response.arrayBuffer()
  const field = own ? null : await entry.field
  if (!field) return { data: bytes }
  return { data: await corrected(bytes, tile, field).catch(() => bytes) }
}

addProtocol(ORTHO_PROTOCOL, orthoTile)

/** La tesela del IGN `bytes`, igualada con `field` (`correctTile`). */
async function corrected(bytes: ArrayBuffer, tile: Tile, field: ToneField): Promise<ImageBitmap> {
  // Como MapLibre decodifica las teselas: con las opciones por defecto.
  const pixels = pixelsOf(await createImageBitmap(new Blob([bytes])))
  correctTile(pixels.data, pixels.width, tile, field)
  return createImageBitmap(pixels)
}

/** La corrección de la zona, leída sin conversión de color para que los niveles salgan tal cual; null si no se puede
 *  leer: la tesela del IGN irá sin igualar. */
async function loadField(correction: ToneCorrection): Promise<ToneField | null> {
  try {
    const response = await fetch(correction.imagen)
    if (!response.ok) return null
    const bitmap = await createImageBitmap(await response.blob(), { colorSpaceConversion: 'none' })
    const { data, width, height } = pixelsOf(bitmap)
    const { z, x0, y0, px, escala } = correction
    return { data, width, height, z, x0, y0, px, scale: escala }
  } catch {
    return null
  }
}

/** Los píxeles RGBA de una imagen ya decodificada, que se cierra. */
function pixelsOf(bitmap: ImageBitmap): ImageData {
  const { width, height } = bitmap
  const canvas =
    typeof OffscreenCanvas === 'function'
      ? new OffscreenCanvas(width, height)
      : Object.assign(document.createElement('canvas'), { width, height })
  const context = canvas.getContext('2d', { willReadFrequently: true }) as
    | OffscreenCanvasRenderingContext2D
    | CanvasRenderingContext2D
    | null
  if (!context) throw new Error('Sin un lienzo 2D para igualar la ortofoto')
  context.drawImage(bitmap, 0, 0)
  bitmap.close()
  return context.getImageData(0, 0, width, height)
}

/** Iguala en su sitio los píxeles RGBA de la tesela `tile`, de `size` × `size`, con el campo de su zona, con la cuenta
 *  de `tesela_fundida` del script: (v + 8) · e^c − 8 por canal, con c bilineal desde el campo en el centro de cada
 *  píxel. Fuera del campo, la de su borde. Para teselas de `field.z` o más cerca. */
export function correctTile(rgba: Uint8ClampedArray, size: number, [z, x, y]: Tile, field: ToneField): void {
  const tilesPerFieldTile = 2 ** (z - field.z)
  const step = field.px / tilesPerFieldTile / size // píxeles del campo por píxel de la tesela
  /** Por fila o columna de la tesela, los dos píxeles del campo de alrededor y el peso del segundo. */
  const axis = (index: number, origin: number, length: number) => {
    const start = (index / tilesPerFieldTile - origin) * field.px - 0.5
    const low = new Int32Array(size)
    const high = new Int32Array(size)
    const weight = new Float32Array(size)
    for (let i = 0; i < size; i++) {
      const at = Math.min(Math.max(start + (i + 0.5) * step, 0), length - 1)
      low[i] = Math.floor(at)
      high[i] = Math.min(low[i]! + 1, length - 1)
      weight[i] = at - low[i]!
    }
    return { low, high, weight }
  }
  const rows = axis(y, field.y0, field.height)
  const cols = axis(x, field.x0, field.width)
  const { data, width, scale } = field
  for (let i = 0; i < size; i++) {
    const top = rows.low[i]! * width
    const bottom = rows.high[i]! * width
    const wy = rows.weight[i]!
    for (let j = 0; j < size; j++) {
      const wx = cols.weight[j]!
      const a = (top + cols.low[j]!) * 4
      const b = (top + cols.high[j]!) * 4
      const c = (bottom + cols.low[j]!) * 4
      const d = (bottom + cols.high[j]!) * 4
      const p = (i * size + j) * 4
      for (let channel = 0; channel < 3; channel++) {
        const upper = data[a + channel]! + (data[b + channel]! - data[a + channel]!) * wx
        const lower = data[c + channel]! + (data[d + channel]! - data[c + channel]!) * wx
        const code = upper + (lower - upper) * wy
        rgba[p + channel] = (rgba[p + channel]! + 8) * Math.exp((code - 128) * scale) - 8
      }
    }
  }
}
