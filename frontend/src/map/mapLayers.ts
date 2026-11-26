import type { Layer } from '@deck.gl/core'
import { FillStyleExtension, type FillStyleExtensionProps, type ProceduralPatternMapping } from '@deck.gl/extensions'
import { PolygonLayer } from '@deck.gl/layers'

import type { Analysis, ContextKind, Contours, NewBurnedArea } from '@/api/types'
import { contextLayers } from '@/viewer/context'
import { type LevelGroup, levelGroups, type Zone, zoneLayers } from '@/viewer/layers'
import { HATCH_MAPPING } from '@/viewer/pattern'
import { DATA_COLOR, DATA_FILL, FILL_ALPHA, levelStyle, MAP_SMOKE_ALPHA } from '@/viewer/styles'

import { type LonLat, ringBox } from './mercator'

const NEW_AREA_COLOR = DATA_COLOR.new_burned_area
const NEW_AREA_FILL_ALPHA = DATA_FILL.new_burned_area.alpha
/** Lo que la escena anterior no vio: una trama blanca vertical, que deja ver lo quemado de debajo y no se confunde con
 *  las del nivel posible (45°) ni con la del humo (−45°). */
const UNSEEN_PATTERN = {
  unseen: { type: 'hatch', angle: 90, strokeWidth: 1, gap: 4 },
} satisfies ProceduralPatternMapping
const FILL_STYLE = new FillStyleExtension({ proceduralPattern: true })
/** El fuego activo de un solo trazo: su línea y, debajo, un halo oscuro que la despega de la ortofoto, como el frente
 *  activo de la maqueta. En px. */
const FIRE_LINE_PX = 1.5
const FIRE_HALO_PX = 4
const FIRE_HALO: [number, number, number, number] = [0, 0, 0, 115]

type Polygon = [number, number][][]

/** Los polígonos en lon/lat del área nueva y de lo que no se vio, una vez por análisis: deck.gl compara `data` por
 *  referencia, y con los mismos datos no vuelve a teselar al acercarse. */
const POLYGONS = new WeakMap<NewBurnedArea, { area: Polygon[]; unseen: Polygon[] }>()

function lonLatPolygons(contours: Contours): Polygon[] {
  return contours.lonlat?.features.flatMap((f) => f.geometry.coordinates) ?? []
}

/** Un alfa de relleno (0–255) con la opacidad de los rellenos (0–1). */
const faded = (alpha: number, opacity: number) => Math.round(alpha * opacity)

/** Las capas del área nueva, sin picking: el tooltip es de las zonas del análisis. */
function newBurnedAreaLayers(area: NewBurnedArea, opacity: number): Layer[] {
  let polygons = POLYGONS.get(area)
  if (!polygons) {
    polygons = { area: lonLatPolygons(area.contours), unseen: lonLatPolygons(area.unseen.contours) }
    POLYGONS.set(area, polygons)
  }
  return [
    new PolygonLayer<Polygon>({
      id: 'new-burned-area',
      data: polygons.area,
      getPolygon: (p) => p,
      filled: true,
      stroked: true,
      getFillColor: [...NEW_AREA_COLOR, faded(NEW_AREA_FILL_ALPHA, opacity)],
      getLineColor: [...NEW_AREA_COLOR, 255],
      lineWidthUnits: 'pixels',
      getLineWidth: 1.5,
      updateTriggers: { getFillColor: opacity },
    }),
    new PolygonLayer<Polygon, FillStyleExtensionProps<Polygon>>({
      id: 'new-burned-area-unseen',
      data: polygons.unseen,
      getPolygon: (p) => p,
      filled: true,
      stroked: false,
      getFillColor: [255, 255, 255, 170],
      extensions: [FILL_STYLE],
      fillPatternEnabled: true,
      fillPatternMapping: UNSEEN_PATTERN,
      fillPatternSizeUnits: 'pixels',
      getFillPattern: () => 'unseen',
    }),
  ]
}

/** Los grupos de zonas que el mapa pinta con deck.gl, en lon/lat: el fuego activo y el humo. El área quemada no: va en
 *  una imagen (`burnedAreaImage.ts`) con la línea del perímetro del incendio en MapLibre (`levelGroups`). Con ellos, el
 *  tooltip de las zonas también en 3D (`pickOnTerrain`). */
export function mapGroups(analysis: Analysis, enabled: ReadonlySet<string>, hideLow: boolean): LevelGroup[] {
  return levelGroups(analysis, enabled, hideLow, 'lonlat')
}

/** Cómo se pintan las capas de deck.gl del mapa. */
export interface MapLayerOptions {
  /** «Niveles de confianza»: el fuego, con la trama y el trazo de cada nivel, como en el visor. */
  levels: boolean
  /** La opacidad de los rellenos, de 0 a 1: la de «Opacidad del relleno». Las líneas no la siguen. */
  opacity: number
  /** Si se enseña el área nueva. */
  newArea: boolean
  /** Las capas de contexto encendidas: el agua y la ciudad. */
  contextShown?: Partial<Record<ContextKind, boolean>>
  /** La intensidad de la trama del humo, de 0 a 1 (`SMOKE_STRENGTH`): con 1, la de siempre. */
  smokeStrength?: number
}

/** Las capas de deck.gl del mapa, de abajo arriba: las capas de contexto, el área nueva, el humo y el fuego activo,
 *  todas encima de las de MapLibre. La opacidad de los rellenos no apaga las líneas. El área quemada no va en deck.gl
 *  (`mapGroups`). Copernicus EMS ya no sale en la web: es la verdad de la validación. Sin georreferencia,
 *  ninguna. */
export function mapLayers(
  analysis: Analysis,
  groups: LevelGroup[],
  { levels, opacity, newArea, contextShown = {}, smokeStrength = 1 }: MapLayerOptions,
): Layer[] {
  if (!analysis.georeference) return []
  const area = newArea ? analysis.new_burned_area : null
  return [
    ...contextLayers(analysis, 'lonlat', contextShown),
    ...(area ? newBurnedAreaLayers(area, opacity) : []),
    ...fireAndSmokeLayers(groups, { levels, opacity, smokeStrength }),
  ]
}

/** El humo y, encima, el fuego activo de unos grupos (los del mapa, en lon/lat, o los del visor, en píxeles), como en
 *  la maqueta v23: el humo, solo su trama suave; el fuego, de un solo trazo (relleno, línea y halo) salvo con «Niveles
 *  de confianza», que le pone la trama y el trazo de cada nivel. La opacidad de los rellenos no apaga las líneas. */
export function fireAndSmokeLayers(
  groups: LevelGroup[],
  { levels, opacity, smokeStrength = 1 }: Pick<MapLayerOptions, 'levels' | 'opacity' | 'smokeStrength'>,
): Layer[] {
  const fire = groups.filter((g) => g.kind === 'active_fire')
  return [
    ...groups.filter((g) => g.kind === 'smoke').map((g) => smokeLayer(g, opacity * smokeStrength)),
    ...(levels ? fire.map((g) => levelLayer(g, opacity)) : fireLayers(fire, opacity)),
  ]
}

/** El humo: solo su trama, suave y sin línea. Se puede tocar, para el tooltip. `opacity` ya lleva la intensidad de la
 *  trama (`smokeStrength`). */
function smokeLayer(group: LevelGroup, opacity: number) {
  return new PolygonLayer<Zone, FillStyleExtensionProps<Zone>>({
    id: group.id,
    data: group.zones,
    getPolygon: (z) => z.polygon,
    visible: group.visible,
    filled: true,
    stroked: false,
    getFillColor: [...DATA_COLOR.smoke, faded(MAP_SMOKE_ALPHA, opacity)],
    pickable: true,
    extensions: [FILL_STYLE],
    fillPatternEnabled: true,
    fillPatternMapping: HATCH_MAPPING,
    fillPatternSizeUnits: 'pixels',
    getFillPattern: () => 'smoke',
    updateTriggers: { getFillColor: opacity },
  })
}

/** El fuego activo de un nivel con «Niveles de confianza» (`zoneLayers`): con la opacidad de los rellenos en su
 *  relleno, sin apagar su línea. El nivel bajo no tiene relleno: solo se puede tocar. */
function levelLayer(group: LevelGroup, opacity: number): Layer {
  const [layer] = zoneLayers([group])
  if (levelStyle(group.level).fill === 'none') return layer!
  return layer!.clone({
    getFillColor: [...DATA_COLOR.active_fire, faded(FILL_ALPHA, opacity)],
    updateTriggers: { getFillColor: opacity },
  })
}

/** Las zonas juntas de los niveles del fuego activo que se ven, una vez por grupos y niveles: deck.gl compara `data`
 *  por referencia. Por las zonas del primer grupo y los niveles que se ven. */
const FIRE_ZONES = new WeakMap<Zone[], Map<string, Zone[]>>()

function shownFireZones(groups: LevelGroup[]): Zone[] {
  const shown = groups.filter((g) => g.visible)
  const key = shown.map((g) => g.level).join(' ')
  let byLevels = FIRE_ZONES.get(groups[0]!.zones)
  if (!byLevels) FIRE_ZONES.set(groups[0]!.zones, (byLevels = new Map()))
  let zones = byLevels.get(key)
  if (!zones) byLevels.set(key, (zones = shown.flatMap((g) => g.zones)))
  return zones
}

/** El fuego activo de un solo trazo, con los niveles que se ven juntos en dos capas: el halo y, encima, el relleno (con
 *  el picking del tooltip) y la línea. En 3D, cada capa se pinta en cada tesela del relieve (`drape.ts`): con una por
 *  nivel y trazo eran seis. */
function fireLayers(groups: LevelGroup[], opacity: number): Layer[] {
  const [first] = groups
  if (!first) return []
  const zones = shownFireZones(groups)
  const common = {
    data: zones,
    getPolygon: (z: Zone) => z.polygon,
    visible: zones.length > 0,
    stroked: true,
    lineWidthUnits: 'pixels' as const,
  }
  return [
    new PolygonLayer<Zone>({
      ...common,
      id: `${first.layerId}-halo`,
      filled: false,
      getLineColor: FIRE_HALO,
      getLineWidth: FIRE_HALO_PX,
    }),
    new PolygonLayer<Zone>({
      ...common,
      id: first.layerId,
      filled: true,
      getFillColor: [...DATA_COLOR.active_fire, faded(FILL_ALPHA, opacity)],
      getLineColor: [...DATA_COLOR.active_fire, 255],
      getLineWidth: FIRE_LINE_PX,
      pickable: true,
      updateTriggers: { getFillColor: opacity },
    }),
  ]
}

/** El margen del encuadre de partida a cada lado del incendio, en partes de su caja: así ocupa unas dos terceras partes
 *  de la vista, con sus alrededores, como en la maqueta. */
const FIRE_MARGIN = 0.2

/** La caja del incendio principal para el encuadre de partida y ⌂ (oeste-sur, este-norte): la del perímetro del
 *  incendio y, sin él, la del área quemada y el fuego activo, con un margen (`FIRE_MARGIN`). Sin nada de eso en lon/lat,
 *  null: el mapa encuadra la huella. */
export function mainFireBounds(analysis: Analysis): [LonLat, LonLat] | null {
  const firePerimeter = analysis.layers.flatMap((l) => l.fire_perimeter?.lonlat?.coordinates ?? [])
  const polygons = firePerimeter.length
    ? firePerimeter
    : analysis.layers
        .filter((l) => l.kind !== 'smoke')
        .flatMap((l) => l.contours?.lonlat?.features.flatMap((f) => f.geometry.coordinates) ?? [])
  // El anillo de fuera basta: los huecos van dentro.
  const [west, south, east, north] = ringBox(polygons.flatMap((polygon) => polygon[0] ?? []))
  if (west > east) return null
  const [dLon, dLat] = [(east - west) * FIRE_MARGIN, (north - south) * FIRE_MARGIN]
  return [
    [west - dLon, south - dLat],
    [east + dLon, north + dLat],
  ]
}

// --- La cuadrícula y los anillos de distancia -------------------------------------------------------------

/** El paso de la cuadrícula y lo que sigue más allá de la huella, en grados. */
const GRID_STEP = 0.1
const GRID_MARGIN = 0.3

/** La cuadrícula de 0,1° sobre la huella, con 0,3° de margen: los meridianos y los paralelos, como líneas. */
export function gridLines(corners: LonLat[]): GeoJSON.FeatureCollection<GeoJSON.LineString> {
  const [west, south, east, north] = ringBox(corners)
  const [w, s, e, n] = [west - GRID_MARGIN, south - GRID_MARGIN, east + GRID_MARGIN, north + GRID_MARGIN]
  const line = (coordinates: LonLat[]): GeoJSON.Feature<GeoJSON.LineString> => ({
    type: 'Feature',
    properties: {},
    geometry: { type: 'LineString', coordinates },
  })
  const steps = (from: number, to: number) => {
    const out: number[] = []
    for (let k = Math.ceil(from / GRID_STEP - 1e-9); k * GRID_STEP <= to + 1e-9; k++) out.push(k * GRID_STEP)
    return out
  }
  return {
    type: 'FeatureCollection',
    features: [
      ...steps(w, e).map((x) =>
        line([
          [x, s],
          [x, n],
        ]),
      ),
      ...steps(s, n).map((y) =>
        line([
          [w, y],
          [e, y],
        ]),
      ),
    ],
  }
}

/** Los anillos, en km: el de 10 km es el radio de los núcleos cercanos (extra `nearby`), y el de 2 km, el del parte. */
export const RING_KM = [2, 5, 10] as const
/** Las celdas de la malla de distancias, como mucho; y su lado, como poco (m). */
const RING_MAX_CELLS = 400_000
const RING_MIN_CELL_M = 80

/** Los anillos de 2, 5 y 10 km alrededor del fuego activo (`polygons`, en lon/lat), como líneas: las isolíneas de una
 *  malla de distancias al fuego (la transformada exacta de Felzenszwalb y Huttenlocher), con una celda de 80 m o más.
 *  Como `anillos()` de la maqueta del cliente final, que hacía el `buffer` en Python. */
export function distanceRings(
  polygons: LonLat[][][],
  kms: readonly number[] = RING_KM,
): GeoJSON.FeatureCollection<GeoJSON.MultiLineString, { km: number }> {
  const rings = polygons.flat()
  if (!rings.length) return { type: 'FeatureCollection', features: [] }
  const [west, south, east, north] = ringBox(rings.flat())
  const mLon = 111_320 * Math.cos((((south + north) / 2) * Math.PI) / 180)
  const mLat = 111_320
  const reach = Math.max(...kms) * 1000
  const width = (east - west) * mLon + 2 * reach
  const height = (north - south) * mLat + 2 * reach
  const cell = Math.max(RING_MIN_CELL_M, Math.sqrt((width * height) / RING_MAX_CELLS))
  // Dos celdas más por lado: las isolíneas no tocan el borde de la malla y salen cerradas.
  const [nx, ny] = [Math.ceil(width / cell) + 4, Math.ceil(height / cell) + 4]
  const x0 = west * mLon - reach - 2 * cell
  const y0 = north * mLat + reach + 2 * cell
  const toCell = ([lon, lat]: LonLat): [number, number] => [(lon * mLon - x0) / cell - 0.5, (y0 - lat * mLat) / cell - 0.5]
  const toLonLat = ([cx, cy]: [number, number]): LonLat => [(x0 + (cx + 0.5) * cell) / mLon, (y0 - (cy + 0.5) * cell) / mLat]

  // El fuego, en la malla: el interior de cada polígono (par-impar, con sus huecos) y sus vértices, por si es más
  // pequeño que una celda.
  const fire = new Uint8Array(nx * ny)
  for (const polygon of polygons) {
    const cellRings = polygon.map((ring) => ring.map(toCell))
    for (const [x, y] of cellRings.flat()) {
      const [i, j] = [Math.round(x), Math.round(y)]
      if (i >= 0 && i < nx && j >= 0 && j < ny) fire[j * nx + i] = 1
    }
    const ys = cellRings.flat().map(([, y]) => y)
    for (let j = Math.max(0, Math.ceil(Math.min(...ys))); j <= Math.min(ny - 1, Math.floor(Math.max(...ys))); j++) {
      const crossings: number[] = []
      for (const ring of cellRings)
        for (let k = 0, m = ring.length - 1; k < ring.length; m = k++) {
          const [xa, ya] = ring[m]!
          const [xb, yb] = ring[k]!
          if (ya > j !== yb > j) crossings.push(xa + ((j - ya) / (yb - ya)) * (xb - xa))
        }
      crossings.sort((a, b) => a - b)
      for (let c = 0; c + 1 < crossings.length; c += 2)
        for (let i = Math.max(0, Math.ceil(crossings[c]!)); i <= Math.min(nx - 1, Math.floor(crossings[c + 1]!)); i++)
          fire[j * nx + i] = 1
    }
  }
  const distance = distanceField(fire, nx, ny)
  return {
    type: 'FeatureCollection',
    features: kms.map((km) => ({
      type: 'Feature',
      properties: { km },
      geometry: {
        type: 'MultiLineString',
        coordinates: isolines(distance, nx, ny, (km * 1000) / cell).map((line) => line.map(toLonLat)),
      },
    })),
  }
}

/** Una pasada de la transformada de distancias de Felzenszwalb y Huttenlocher: la envolvente inferior de parábolas de
 *  los valores `f` (distancias al cuadrado), en su sitio. */
function lowerEnvelope(f: Float64Array): void {
  const n = f.length
  const v = new Int32Array(n)
  const z = new Float64Array(n + 1)
  const source = Float64Array.from(f)
  const cross = (q: number, p: number) => (source[q]! + q * q - (source[p]! + p * p)) / (2 * q - 2 * p)
  let k = 0
  z[0] = -Infinity
  z[1] = Infinity
  for (let q = 1; q < n; q++) {
    let s = cross(q, v[k]!)
    while (s <= z[k]!) s = cross(q, v[--k]!)
    v[++k] = q
    z[k] = s
    z[k + 1] = Infinity
  }
  k = 0
  for (let q = 0; q < n; q++) {
    while (z[k + 1]! < q) k++
    f[q] = (q - v[k]!) ** 2 + source[v[k]!]!
  }
}

/** La distancia euclídea de cada celda a la marcada más cercana, en celdas: la transformada exacta en dos pasadas
 *  (Felzenszwalb y Huttenlocher, 2012), por columnas y por filas. */
function distanceField(marked: Uint8Array, nx: number, ny: number): Float64Array {
  const far = 1e20
  const grid = new Float64Array(nx * ny)
  for (let k = 0; k < grid.length; k++) grid[k] = marked[k] ? 0 : far
  const column = new Float64Array(ny)
  for (let x = 0; x < nx; x++) {
    for (let y = 0; y < ny; y++) column[y] = grid[y * nx + x]!
    lowerEnvelope(column)
    for (let y = 0; y < ny; y++) grid[y * nx + x] = column[y]!
  }
  const row = new Float64Array(nx)
  for (let y = 0; y < ny; y++) {
    for (let x = 0; x < nx; x++) row[x] = grid[y * nx + x]!
    lowerEnvelope(row)
    for (let x = 0; x < nx; x++) grid[y * nx + x] = Math.sqrt(row[x]!)
  }
  return grid
}

/** Las isolíneas de `level` de una malla, con los cuadrados en marcha (los dos casos ambiguos, por la media de las
 *  cuatro esquinas), unidas en líneas por los bordes que cruzan: (x, y) en celdas. Las cerradas acaban en su primer
 *  punto. */
function isolines(values: Float64Array, nx: number, ny: number, level: number): [number, number][][] {
  const value = (i: number, j: number) => values[j * nx + i]!
  /** El punto donde la isolínea cruza el borde que va de (i, j) a (i + di, j + dj), con la clave de ese borde. */
  const edge = (i: number, j: number, di: number, dj: number): [string, [number, number]] => {
    const t = (level - value(i, j)) / (value(i + di, j + dj) - value(i, j))
    return [`${i},${j},${di}`, [i + di * t, j + dj * t]]
  }
  const links = new Map<string, string[]>()
  const points = new Map<string, [number, number]>()
  const link = ([a, pa]: [string, [number, number]], [b, pb]: [string, [number, number]]) => {
    points.set(a, pa)
    points.set(b, pb)
    links.set(a, [...(links.get(a) ?? []), b])
    links.set(b, [...(links.get(b) ?? []), a])
  }
  for (let j = 0; j + 1 < ny; j++)
    for (let i = 0; i + 1 < nx; i++) {
      const over = (di: number, dj: number) => value(i + di, j + dj) >= level
      const code = (over(0, 0) ? 8 : 0) | (over(1, 0) ? 4 : 0) | (over(1, 1) ? 2 : 0) | (over(0, 1) ? 1 : 0)
      if (code === 0 || code === 15) continue
      const top = () => edge(i, j, 1, 0)
      const right = () => edge(i + 1, j, 0, 1)
      const bottom = () => edge(i, j + 1, 1, 0)
      const left = () => edge(i, j, 0, 1)
      const middle = (value(i, j) + value(i + 1, j) + value(i, j + 1) + value(i + 1, j + 1)) / 4 >= level
      if (code === 1 || code === 14) link(left(), bottom())
      else if (code === 2 || code === 13) link(bottom(), right())
      else if (code === 3 || code === 12) link(left(), right())
      else if (code === 4 || code === 11) link(top(), right())
      else if (code === 6 || code === 9) link(top(), bottom())
      else if (code === 7 || code === 8) link(left(), top())
      else if (code === 5 === middle) {
        link(left(), top())
        link(bottom(), right())
      } else {
        link(left(), bottom())
        link(top(), right())
      }
    }
  // Las líneas: desde una punta las abiertas (las que tocan el borde de la malla) y, después, las cerradas.
  const used = new Set<string>()
  const walk = (start: string): [number, number][] => {
    const line = [points.get(start)!]
    used.add(start)
    let current = start
    for (;;) {
      const next = links.get(current)!.find((k) => !used.has(k))
      if (next === undefined) {
        if (links.get(current)!.includes(start) && line.length > 2) line.push(points.get(start)!)
        return line
      }
      used.add(next)
      line.push(points.get(next)!)
      current = next
    }
  }
  const lines: [number, number][][] = []
  for (const [key, list] of links) if (list.length === 1 && !used.has(key)) lines.push(walk(key))
  for (const key of links.keys()) if (!used.has(key)) lines.push(walk(key))
  return lines
}
