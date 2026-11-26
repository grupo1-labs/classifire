import {
  addProtocol,
  AJAXError,
  type GetResourceResponse,
  type MapOptions,
  type Map as MapLibreMap,
  type RasterDEMSourceSpecification,
  type RequestParameters,
  type SkySpecification,
} from 'maplibre-gl'
import type { PMTiles } from 'pmtiles'

import type { Analysis } from '@/api/types'

import { EXAGGERATION, reliefExaggeration } from './camera'
import { addGroundLayer, RELIEF_SHADE, uncachedArchive } from './ground'
import { footprintBounds, footprintCenter, type LonLat, type LonLatBox, type Tile, tileAt, toMercator } from './mercator'

// La vista 3D (`terrain_view`): la pestaña Mapa inclinada sobre el relieve, con una cámara que no cambia la
// imagen al girar y el cielo detrás del mapa. Nuestras capas de deck.gl van pegadas al relieve (`drape.ts`). Lo
// confirma el código de MapLibre 6.14 del proyecto; lo que usa de dentro va marcado, para mirarlo al cambiar de versión.

/** La exageración del relieve y cómo crece con la inclinación: en `camera.ts`, que App carga sin MapLibre. */
export { EXAGGERATION, reliefExaggeration }
/** La fuente del relieve en el estilo. */
export const TERRAIN_SOURCE = 'terrain'

/** La cámara, estable:
 *  - el filtro anisótropo siempre: por defecto la imagen cambia al pasar de 20° de inclinación;
 *  - el centro a altura fija: pegado al relieve (lo de por defecto), la vista «respira» al pasar sobre las montañas.
 *    En 3D, al pararse, la cámara lo pasa al relieve sin moverse (`centerOnTerrain`); mientras se mueve, no
 *    cambia;
 *  - hasta 80° de inclinación: más, y el horizonte baja hasta casi la mitad de la pantalla. */
export const CAMERA_OPTIONS = {
  anisotropicFilterPitch: 0,
  centerClampedToGround: false,
  maxPitch: 80,
} satisfies Partial<MapOptions>

/** El detalle de las teselas con la cámara inclinada (`setSourceTileLodParams`), tras cargar el estilo. Por defecto
 *  (9,314 y 3) lo lejano se ve borroso; con 6 niveles distintos en pantalla y hasta 4 veces más teselas en lo lejano,
 *  conserva la resolución. (4, 10) se ve apenas más nítido y carga un 45 % más de teselas. */
export const TILE_LOD: [maxZoomLevelsOnScreen: number, tileCountMaxMinRatio: number] = [6, 4]


/** La vista 3D sigue a la inclinación de la cámara, la muevan los botones, el ratón, la brújula o la presentación: al
 *  inclinarse se pone el relieve, con la exageración de `reliefExaggeration`, y al volver a la vertical se quitan el
 *  relieve y la altura del centro en cuanto la cámara se para. Sin la fuente del relieve, el mapa se inclina plano.
 *  `onChange` avisa al entrar en la vista 3D (inclinada) o al salir. Devuelve la función que deja de seguirla. */
export function followPitch(map: MapLibreMap, onChange: (terrainView: boolean) => void): () => void {
  let terrainView = false
  const onMove = () => {
    const pitch = map.getPitch()
    if (pitch > 0 && !map.getTerrain() && map.getSource(TERRAIN_SOURCE)) {
      map.setTerrain({ source: TERRAIN_SOURCE, exaggeration: EXAGGERATION })
      indexTerrainTiles(map)
    }
    // Se cambia sin `setTerrain`, que rehace el relieve entero.
    if (map.terrain) map.terrain.exaggeration = reliefExaggeration(pitch)
    if (pitch > 0 !== terrainView) {
      terrainView = pitch > 0
      onChange(terrainView)
    }
  }
  // En vertical, el mapa de 2D: fuera el relieve y el centro a 0 m, a la vez. Lo hace aquí, la mueva quien la mueva.
  const onMoveEnd = () => {
    if (map.getPitch() !== 0) return
    if (map.getTerrain()) map.setTerrain(null)
    if (map.getCenterElevation() !== 0) map.setCenterElevation(0)
  }
  map.on('move', onMove)
  map.on('moveend', onMoveEnd)
  return () => {
    map.off('move', onMove)
    map.off('moveend', onMoveEnd)
  }
}

/** Km de margen de la cámara alrededor de la huella: los 50 km del relieve de detalle que baja
 *  `scripts/descargar_relieve.py` alrededor de las escenas, menos los 20 en los que se funde con el relieve amplio
 *  (en los que bajaba a 0 m). */
const MARGIN_KM = 30
/** Km del borde de la caja del detalle en los que se funde con el relieve amplio, si los metadatos no lo dicen. */
const DEFAULT_FADE_KM = 20
const KM_PER_DEGREE = 111.32

/** Hasta dónde va la cámara (`maxBounds`): la huella con 30 km de margen y, si se sabe la caja del relieve de detalle
 *  (`reliefBox`), sin entrar en los últimos `fadeKm` de ella, donde se funde con el relieve amplio: la cámara se queda
 *  sobre el detalle. MapLibre no deja que la pantalla salga de ahí y acerca la cámara si no cabe: ese es su zoom
 *  mínimo. Más allá, el relieve amplio sigue hasta la costa.
 *  La caja nunca recorta la imagen: por el lado en que no la cubre (La Mierla cae en la caja de Tres Cantos, pero su
 *  incendio queda fuera de ella), vale el margen de 30 km. */
export function cameraBounds(corners: LonLat[], reliefBox: LonLatBox | null, fadeKm = DEFAULT_FADE_KM): LonLatBox {
  const [[west, south], [east, north]] = footprintBounds(corners)
  const kmLon = KM_PER_DEGREE * Math.cos((((south + north) / 2) * Math.PI) / 180)
  const lon = MARGIN_KM / kmLon
  const lat = MARGIN_KM / KM_PER_DEGREE
  const bounds: LonLatBox = [west - lon, south - lat, east + lon, north + lat]
  if (!reliefBox) return bounds
  const [rWest, rSouth, rEast, rNorth] = reliefBox
  const clamped: LonLatBox = [
    Math.max(bounds[0], rWest + fadeKm / kmLon),
    Math.max(bounds[1], rSouth + fadeKm / KM_PER_DEGREE),
    Math.min(bounds[2], rEast - fadeKm / kmLon),
    Math.min(bounds[3], rNorth - fadeKm / KM_PER_DEGREE),
  ]
  return [
    clamped[0] <= west ? clamped[0] : bounds[0],
    clamped[1] <= south ? clamped[1] : bounds[1],
    clamped[2] >= east ? clamped[2] : bounds[2],
    clamped[3] >= north ? clamped[3] : bounds[3],
  ]
}

/** Dónde está el horizonte, en px desde arriba del mapa, con la fórmula de MapLibre 6.14 (`getMercatorHorizon`, que
 *  coloca su cielo): alto/2 − distancia de la cámara · min(tan(90° − inclinación) · 0,85, tan(89,25° − inclinación)).
 *  El cielo de MapLibre es transparente y el de verdad es el fondo del mapa: se coloca con esta línea. */
export function horizonY(height: number, pitch: number, fovDeg: number): number {
  const rad = (deg: number) => (deg * Math.PI) / 180
  const cameraToCenter = height / 2 / Math.tan(rad(fovDeg) / 2)
  return height / 2 - cameraToCenter * Math.min(Math.tan(rad(90 - pitch)) * 0.85, Math.tan(rad(89.25 - pitch)))
}

/** El cielo de MapLibre, transparente: el degradado del cielo es el fondo del mapa, detrás del relieve, así que la
 *  montaña que asoma por encima del horizonte lo tapa y no se corta. La niebla, del gris del horizonte, cubre lo
 *  lejano desde el 30 % del camino. MapLibre solo la pone pasados 60° de inclinación. */
function skySpec(fogColor: string): SkySpecification {
  return {
    'sky-color': 'rgba(0, 0, 0, 0)',
    'horizon-color': 'rgba(0, 0, 0, 0)',
    'fog-color': fogColor,
    'sky-horizon-blend': 1,
    'horizon-fog-blend': 1,
    'fog-ground-blend': 0.3,
    'atmosphere-blend': 0,
  }
}

/** Un color del tema de la página. */
const themeColor = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim()

/** El cielo detrás del mapa, con el mapa ya cargado: el fondo del contenedor pone el degradado del cielo a la altura
 *  del horizonte (`--horizon-y`, de `horizonY`), y el suelo de fuera de las imágenes y la niebla van del gris del tema,
 *  para que el final del suelo se funda con el cielo: nada en negro. Siguen al tema. Devuelve la función que los deja
 *  de seguir. */
export function followSky(map: MapLibreMap): () => void {
  const paint = () => {
    const ground = themeColor('--mapa-suelo')
    if (ground) map.setPaintProperty('background', 'background-color', ground)
    map.setSky(skySpec(themeColor('--mapa-niebla') || ground))
  }
  // Solo cuando la línea se mueve: cambiar el estilo en cada fotograma obliga al navegador a recalcularlo.
  let height = 0
  let horizon = NaN
  const place = () => {
    height ||= map.getContainer().clientHeight
    const y = Math.round(horizonY(height, map.getPitch(), map.getVerticalFieldOfView()))
    if (y === horizon) return
    horizon = y
    map.getContainer().style.setProperty('--horizon-y', `${y}px`)
  }
  const resize = () => {
    height = 0
    place()
  }
  paint()
  place()
  map.on('move', place)
  map.on('resize', resize)
  const themes = new MutationObserver(paint)
  themes.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
  return () => {
    themes.disconnect()
    map.off('move', place)
    map.off('resize', resize)
  }
}

/** El relieve que se ha encontrado: su fuente de MapLibre y hasta dónde puede ir la cámara sobre él. */
export interface Relief {
  source: RasterDEMSourceSpecification
  bounds: LonLatBox
}

/** El sombreado del relieve, `RELIEF_SHADE`: debajo de la ortofoto, así que solo se ve fuera de ella, sobre
 *  el gris del suelo, como la capa `relieve` de la maqueta. Con él, el relieve sigue hasta el horizonte. */
/** El zoom más alto del sombreado: el del relieve de la maqueta. Más cerca, MapLibre lo amplía: con el detalle del
 *  GLO-30 (z12), lo de cerca salía casi blanco, y prepara 16 veces menos teselas. */
const SHADE_MAXZOOM = 10
/** El de la maqueta, con la luz fija al mapa: si no, gira con la vista. */
const SHADE_PAINT = {
  'hillshade-illumination-anchor': 'map',
  'hillshade-exaggeration': 0.7,
  'hillshade-shadow-color': '#000000',
  'hillshade-highlight-color': '#ffffff',
} as const

/** Pone el relieve encontrado en el mapa ya cargado: su fuente, que la vista 3D usa al inclinarse; su sombreado,
 *  justo encima del fondo neutro y debajo de todo lo demás, y hasta dónde va la cámara. El sombreado lee otra fuente
 *  con las mismas teselas, hasta `SHADE_MAXZOOM`: MapLibre avisa si comparte la del relieve, porque se ve peor. */
export function addRelief(map: MapLibreMap, { source, bounds }: Relief): void {
  map.addSource(TERRAIN_SOURCE, source)
  map.addSource(RELIEF_SHADE, { ...source, maxzoom: Math.min(source.maxzoom ?? SHADE_MAXZOOM, SHADE_MAXZOOM) })
  addGroundLayer(map, { id: RELIEF_SHADE, type: 'hillshade', source: RELIEF_SHADE, paint: SHADE_PAINT })
  map.setMaxBounds(bounds)
}

/** El PMTiles del relieve sin conexión, que sirve la API (`scripts/descargar_relieve.py`). MapLibre lo lee con el
 *  protocolo `relief://` (`reliefTile`). */
const PMTILES_PATH = '/api/terrain.pmtiles'
const RELIEF_PROTOCOL = 'relief'
/** Los PMTiles del relieve que ha abierto `localRelief`, por su URL: de ellos lee `reliefTile`. */
const archives = new Map<string, PMTiles>()

/** Una tesela del relieve sin conexión para MapLibre (`relief://<URL del PMTiles>/{z}/{x}/{y}`). Si el PMTiles no la
 *  tiene, un 404, como un servidor de teselas: MapLibre pide entonces la de un zoom menor y la amplía. Es lo que
 *  necesita el PMTiles, que tiene z10–z12 solo cerca de las escenas y más lejos se queda en z9
 *  (`scripts/descargar_relieve.py`). Con el protocolo `pmtiles://`, que no da nada, MapLibre 6.14 la da por cargada
 *  sin alturas y deja ahí un pozo a 0 m. */
export async function reliefTile(
  { url }: Pick<RequestParameters, 'url'>,
  abort: AbortController,
): Promise<GetResourceResponse<ArrayBuffer>> {
  const [, archive, z, x, y] = /^relief:\/\/(.+)\/(\d+)\/(\d+)\/(\d+)$/.exec(url) ?? []
  const tile = archive && (await archives.get(archive)?.getZxy(Number(z), Number(x), Number(y), abort.signal))
  if (!tile) throw new AJAXError(404, 'Not Found', url, new Blob())
  return { data: tile.data }
}
addProtocol(RELIEF_PROTOCOL, reliefTile)
/** Las teselas de relieve públicas en línea (Terrain Tiles en AWS, sin cuenta), para la URL pública: Terrarium, como
 *  el PMTiles. */
const ONLINE_TILES = 'https://elevation-tiles-prod.s3.amazonaws.com/terrarium/{z}/{x}/{y}.png'
const ONLINE_ATTRIBUTION = 'Relieve: Terrain Tiles de Mapzen en AWS (SRTM, GMTED, ETOPO1, EU-DEM y otras fuentes)'
/** Hasta z12: en z13–14, el DEM de AWS es el mismo de 30 m ampliado, y pintarlo costaba más al girar. */
const ONLINE_MAX_ZOOM = 12
/** El zoom de la tesela con la que se prueban las teselas en línea: a z10, unos 30 km de lado. */
const PROBE_ZOOM = 10
/** Ms que se espera a cada fuente: con la red a medias, el botón 3D y la cámara de la presentación no esperan más. */
export const PROBE_TIMEOUT_MS = 5000

/** Lo que dice el PMTiles del relieve en sus metadatos. */
interface ReliefMetadata {
  attribution?: string
  zonas?: Record<string, LonLatBox>
  fundido_km?: number
}

/** El relieve de la vista 3D: el PMTiles que sirve la API si su caja tiene la huella; si no, las teselas en línea si
 *  responden. Va con la fuente externa `basemap`, porque es fondo, como la ortofoto: sin ella, no hay relieve y no se
 *  pide nada. */
export async function findRelief(analysis: Analysis, signal: AbortSignal): Promise<Relief | null> {
  const corners = analysis.georeference?.corners_lonlat
  if (!analysis.external_sources?.includes('basemap') || !corners) return null
  const center = footprintCenter(corners)
  const local = await withTimeout(localRelief(corners, center)).catch(() => null)
  if (local || signal.aborted) return local
  return withTimeout(onlineRelief(corners, center, signal)).catch(() => null)
}

/** `promise`, o un error si tarda más de `PROBE_TIMEOUT_MS`. */
function withTimeout<T>(promise: Promise<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('La fuente del relieve no responde.')), PROBE_TIMEOUT_MS)
    promise.then(resolve, reject).finally(() => clearTimeout(timer))
  })
}

async function localRelief(corners: LonLat[], [lon, lat]: LonLat): Promise<Relief | null> {
  const url = new URL(PMTILES_PATH, location.href).href
  const archive = uncachedArchive(url)
  const metadata = (await archive.getMetadata()) as ReliefMetadata
  const reliefBox = Object.values(metadata.zonas ?? {}).find(([w, s, e, n]) => w <= lon && lon <= e && s <= lat && lat <= n)
  if (!reliefBox) return null
  const header = await archive.getHeader()
  archives.set(url, archive)
  return {
    source: {
      type: 'raster-dem',
      tiles: [`${RELIEF_PROTOCOL}://${url}/{z}/{x}/{y}`],
      minzoom: header.minZoom,
      maxzoom: header.maxZoom,
      bounds: [header.minLon, header.minLat, header.maxLon, header.maxLat],
      encoding: 'terrarium',
      tileSize: 256,
      attribution: metadata.attribution,
    },
    bounds: cameraBounds(corners, reliefBox, metadata.fundido_km),
  }
}

async function onlineRelief(corners: LonLat[], center: LonLat, signal: AbortSignal): Promise<Relief | null> {
  const [z, x, y] = tileAt(center, PROBE_ZOOM)
  const probe = ONLINE_TILES.replace('{z}', String(z)).replace('{x}', String(x)).replace('{y}', String(y))
  if (!(await fetch(probe, { signal })).ok) return null
  return {
    source: {
      type: 'raster-dem',
      tiles: [ONLINE_TILES],
      encoding: 'terrarium',
      tileSize: 256,
      maxzoom: ONLINE_MAX_ZOOM,
      attribution: ONLINE_ATTRIBUTION,
    },
    bounds: cameraBounds(corners, null),
  }
}

// --- La altura del relieve para la cámara ------------------------------------------------------------------

/** El zoom del relieve que se lee en el navegador: el del sombreado, que ya se pide. A z10, ~120 m por píxel. */
const DEM_ZOOM = 10
const DEM_TILE_PX = 256

/** Las alturas de una tesela Terrarium (RGBA): (R · 256 + G + B / 256) − 32768 m. */
export function terrariumHeights(rgba: Uint8ClampedArray): Float32Array {
  const heights = new Float32Array(rgba.length / 4)
  for (let i = 0; i < heights.length; i++)
    heights[i] = rgba[i * 4]! * 256 + rgba[i * 4 + 1]! + rgba[i * 4 + 2]! / 256 - 32768
  return heights
}

/** Los zooms a los que se baja si falta la tesela de z10: el relieve sin conexión solo tiene z10–z12 cerca de las
 *  escenas, y más lejos se queda en z9 (`scripts/descargar_relieve.py`). */
const DEM_FALLBACK_ZOOMS = 2

/** El relieve de z10 leído en el navegador: la altura de cualquier punto sin esperar a que MapLibre pinte su tesela.
 *  Lo usan la línea de visión (`clearView`) y el centro de la cámara en 3D, como el `alturaMerc()` de la maqueta del
 *  cliente final. Donde falta la tesela de z10, la de z9 y, si no, la de z8. `read` da las alturas de una tesela
 *  (256 × 256, sin exagerar) o null si no la hay: sin ninguna, 0 m. */
export class DemTiles {
  private readonly tiles = new Map<string, Float32Array | null>()
  private readonly reading = new Map<string, Promise<void>>()
  private readonly read: (tile: Tile) => Promise<Float32Array | null>
  private readonly zoom: number

  constructor(read: (tile: Tile) => Promise<Float32Array | null>, zoom = DEM_ZOOM) {
    this.read = read
    this.zoom = zoom
  }

  /** Lee las teselas que hacen falta para la altura de estos puntos, cada una una vez: las de z10 y, donde falta
   *  alguna o no tiene dato, las del zoom de debajo. */
  async load(points: LonLat[]): Promise<void> {
    for (let zoom = this.zoom; zoom >= this.zoom - DEM_FALLBACK_ZOOMS; zoom--) {
      const keys = new Set(points.flatMap((point) => this.samples(point, zoom).map(({ key }) => key)))
      await Promise.all([...keys].map((key) => this.readOnce(key)))
      points = points.filter((point) => this.sample(point, zoom) === undefined)
      if (!points.length) return
    }
  }

  /** La altura del relieve en `at`, sin exagerar (m), interpolada entre los centros de los cuatro píxeles de alrededor,
   *  como la pinta MapLibre, en el zoom más alto que la tiene; null si falta leer alguna tesela (`load`); sin ninguna,
   *  0 m. */
  height(at: LonLat): number | null {
    for (let zoom = this.zoom; zoom >= this.zoom - DEM_FALLBACK_ZOOMS; zoom--) {
      const height = this.sample(at, zoom)
      if (height !== undefined) return height
    }
    return 0
  }

  /** La altura en `at` a `zoom`: null si falta leer alguna de sus cuatro teselas; undefined si alguna no está o tiene
   *  0 m justo ahí, que es la falta de dato del relieve sin conexión fuera de la caja de su detalle (con el mar a 0 m,
   *  el zoom de debajo da lo mismo). */
  private sample(at: LonLat, zoom: number): number | null | undefined {
    const samples = this.samples(at, zoom)
    if (samples.some(({ key }) => !this.tiles.has(key))) return null
    let total = 0
    for (const { key, index, weight } of samples) {
      const height = this.tiles.get(key)?.[index]
      if (!height) return undefined
      total += height * weight
    }
    return total
  }

  /** Lee una tesela, una vez. */
  private readOnce(key: string): Promise<void> | null {
    if (this.tiles.has(key)) return null
    let reading = this.reading.get(key)
    if (!reading) {
      const tile = key.split('/').map(Number) as Tile
      reading = this.read(tile).then(
        (heights) => void this.tiles.set(key, heights),
        () => void this.tiles.set(key, null),
      )
      this.reading.set(key, reading)
    }
    return reading
  }

  /** Los cuatro píxeles de alrededor de un punto a `zoom`: su tesela, su índice y su peso. */
  private samples(at: LonLat, zoom: number) {
    const [x, y] = toMercator(at)
    const size = DEM_TILE_PX * 2 ** zoom
    const [px, py] = [x * size - 0.5, y * size - 0.5]
    const [ix, iy] = [Math.floor(px), Math.floor(py)]
    const [fx, fy] = [px - ix, py - iy]
    return [
      [ix, iy, (1 - fx) * (1 - fy)],
      [ix + 1, iy, fx * (1 - fy)],
      [ix, iy + 1, (1 - fx) * fy],
      [ix + 1, iy + 1, fx * fy],
    ].map(([gx, gy, weight]) => ({
      key: `${zoom}/${Math.floor(gx! / DEM_TILE_PX)}/${Math.floor(gy! / DEM_TILE_PX)}`,
      index: (gy! % DEM_TILE_PX) * DEM_TILE_PX + (gx! % DEM_TILE_PX),
      weight: weight!,
    }))
  }
}

/** Las teselas de z10 del relieve encontrado, decodificadas: las del PMTiles sin conexión, por su protocolo, o las de
 *  en línea. Sin la tesela, null. Solo en el navegador (`createImageBitmap`). */
export function reliefReader({ source }: Relief): (tile: Tile) => Promise<Float32Array | null> {
  const template = source.tiles?.[0]
  return async ([z, x, y]) => {
    if (!template) return null
    const url = template.replace('{z}', String(z)).replace('{x}', String(x)).replace('{y}', String(y))
    const bytes = url.startsWith(`${RELIEF_PROTOCOL}://`)
      ? (await reliefTile({ url }, new AbortController()).catch(() => null))?.data
      : await fetch(url).then((r) => (r.ok ? r.arrayBuffer() : null))
    if (!bytes) return null
    const bitmap = await createImageBitmap(new Blob([bytes]), { premultiplyAlpha: 'none', colorSpaceConversion: 'none' })
    const canvas = new OffscreenCanvas(bitmap.width, bitmap.height)
    const context = canvas.getContext('2d', { willReadFrequently: true })
    if (!context) return null
    context.drawImage(bitmap, 0, 0)
    bitmap.close()
    return terrariumHeights(context.getImageData(0, 0, canvas.width, canvas.height).data)
  }
}

/** Lo que se lee de MapLibre para la altura del suelo. `terrain.exaggeration` es interno: la vista 3D lo cambia con la
 *  inclinación sin rehacer el relieve (`followPitch`). */
type ReliefMap = Pick<MapLibreMap, 'getTerrain' | 'queryTerrainElevation'> & {
  terrain?: { exaggeration: number } | null
}

/** El suelo bajo `at`, sin exagerar (m): el de MapLibre si ya tiene la tesela y el relieve está entero (desde 20°); si
 *  no, el de z10 (`dem`). MapLibre da 0, y no null, mientras no ha llegado la tesela: justo después de poner el relieve,
 *  al pasar a 3D, el centro se quedaba a 0 m. Por debajo de 20°, su altura puede llevar la exageración de antes. */
export function groundAt(map: ReliefMap, dem: Pick<DemTiles, 'height'> | null, at: LonLat): number {
  const full = map.getTerrain() && map.terrain?.exaggeration === EXAGGERATION
  const drawn = full ? map.queryTerrainElevation(at) : null
  if (drawn != null && drawn > 0) return drawn / EXAGGERATION
  return dem?.height(at) ?? 0
}

/** Lo que tiene que estar el centro fuera del relieve para pasarlo a él (m). */
const SETTLE_MIN_M = 1
/** Lo que se mueve el centro, como poco, al asentarse al llegar a lo elegido (m). */
const TARGET_MIN_M = 40

/** Al llegar a lo elegido en 3D, la altura a la que va el centro: la del relieve bajo él, ya pintado. Se vuela con el
 *  relieve de z10, que puede ir unas decenas de metros por encima o por debajo, y sin esto lo elegido quedaba fuera del
 *  centro del área libre. La cámara lo mueve en 0,4 s (`ZoneCamera.settleTo`): es el final del vuelo. Al soltarla tras
 *  moverla a mano, no: allí el centro pasa al relieve sin mover la cámara (`centerOnTerrain`). Null en 2D, sin
 *  relieve, sin saber el suelo o si ya está a menos de 40 m. `ground`: el suelo bajo un punto, sin exagerar. */
export function settleTarget(
  map: Pick<MapLibreMap, 'getTerrain' | 'getPitch' | 'getCenter' | 'getCenterElevation'>,
  ground: (at: LonLat) => number,
): number | null {
  const pitch = map.getPitch()
  if (!map.getTerrain() || pitch <= 0) return null
  const { lng, lat } = map.getCenter()
  const height = ground([lng, lat]) * reliefExaggeration(pitch)
  if (!(height > 0) || Math.abs(height - map.getCenterElevation()) < TARGET_MIN_M) return null
  return height
}

/** La parte de la transformación de MapLibre 6.14 que usa `centerOnTerrain`. Es interna, como `exposeTransform`. */
interface AnchorTransform {
  clone(): AnchorTransform
  recalculateZoomAndCenter(terrain: unknown): void
  center: { lng: number; lat: number }
  zoom: number
  elevation: number
}

/** En 3D, cuando la cámara se para, dónde queda su centro si se pasa al relieve bajo el centro de la vista con la cámara
 *  donde está: el centro, su altura y el zoom que dejan la vista igual. Así el centro, sobre el que gira, está
 *  en el suelo, y la vista no sube ni baja: antes se subía o bajaba el centro a la altura del relieve con el zoom fijo,
 *  y al soltarla la cámara se movía sola cientos de metros. Lo calcula `recalculateZoomAndCenter` de MapLibre 6.14,
 *  interno, que es lo que hace MapLibre al soltar con `centerClampedToGround`, aquí apagado para que la vista no
 *  «respire» mientras se mueve. Null en 2D, sin relieve, sin esa transformación o si ya está en el suelo. */
export function centerOnTerrain(
  map: Pick<MapLibreMap, 'getPitch' | 'getCenterElevation'> & { terrain?: unknown; transform?: unknown },
): { center: LonLat; zoom: number; elevation: number } | null {
  const transform = map.transform as Partial<AnchorTransform> | undefined
  if (map.getPitch() <= 0 || !map.terrain || typeof transform?.clone !== 'function') return null
  const tr = transform.clone()
  if (typeof tr.recalculateZoomAndCenter !== 'function') return null
  tr.recalculateZoomAndCenter(map.terrain)
  if (!(Math.abs(tr.elevation - map.getCenterElevation()) >= SETTLE_MIN_M)) return null
  return { center: [tr.center.lng, tr.center.lat], zoom: tr.zoom, elevation: tr.elevation }
}

/** El índice de teselas del relieve. MapLibre 6.14, en cada fotograma, busca para cada tesela de cada fuente qué
 *  teselas del relieve toca (`_getTerrainCoordsForRegularTile`): las recorre todas y crea un clon y una matriz por
 *  pareja, aunque no se toquen. Con ~240 teselas era más de la mitad del fotograma. Aquí se le pasan solo las que
 *  pueden tocarse (la misma, sus antepasadas y sus descendientes), con el mismo resultado. Es código interno de
 *  MapLibre: si ya no está, avisa en la consola y no hace nada. Va tras cada `setTerrain`, que rehace el relieve. */
export function indexTerrainTiles(map: MapLibreMap): boolean {
  const manager = map.terrain?.tileManager
  const original = manager?._getTerrainCoordsForRegularTile
  if (!manager || !original) {
    console.warn('El índice del relieve no se pone: MapLibre ya no tiene _getTerrainCoordsForRegularTile.')
    return false
  }
  type Manager = typeof manager
  const key = (z: number, x: number, y: number) => `${z}/${x}/${y}`
  const push = (index: Map<string, string[]>, at: string, value: string) => {
    const list = index.get(at)
    if (list) list.push(value)
    else index.set(at, [value])
  }
  let keys: string[] | null = null
  let same = new Map<string, string[]>()
  let below = new Map<string, string[]>()
  manager._getTerrainCoordsForRegularTile = function (this: Manager, tileID) {
    const all = this._renderableTilesKeys
    if (all !== keys) {
      // MapLibre rehace la lista en cada `update()`.
      keys = all
      same = new Map()
      below = new Map()
      for (const k of all) {
        const { z, x, y } = this._tiles[k]!.tileID.canonical
        push(same, key(z, x, y), k)
        for (let dz = 1; dz <= z; dz++) push(below, key(z - dz, x >> dz, y >> dz), k)
      }
    }
    const { z, x, y } = tileID.canonical
    const candidates = [...(same.get(key(z, x, y)) ?? []), ...(below.get(key(z, x, y)) ?? [])]
    for (let dz = 1; dz <= z; dz++) candidates.push(...(same.get(key(z - dz, x >> dz, y >> dz)) ?? []))
    this._renderableTilesKeys = candidates
    try {
      return original.call(this, tileID)
    } finally {
      this._renderableTilesKeys = all
    }
  }
  return true
}
