// @vitest-environment jsdom
import {
  AJAXError,
  type LayerSpecification,
  type Map as MapLibreMap,
  type RasterDEMSourceSpecification,
  type SourceSpecification,
} from 'maplibre-gl'
import { zxyToTileId } from 'pmtiles'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { Analysis } from '@/api/types'
import { makeAnalysis } from '@/viewer/fixtures'

import { RELIEF_SHADE } from './ground'

import type { LonLat, LonLatBox, Tile } from './mercator'
import {
  addRelief,
  cameraBounds,
  DemTiles,
  EXAGGERATION,
  findRelief,
  followPitch,
  groundAt,
  horizonY,
  indexTerrainTiles,
  PROBE_TIMEOUT_MS,
  reliefExaggeration,
  reliefTile,
  centerOnTerrain,
  settleTarget,
  TERRAIN_SOURCE,
  terrariumHeights,
} from './terrain'

/** La huella del análisis de la Sierra Oeste del 24 jul en el mapa (`sierra-oeste-2026-07-24-mapa`). */
const SIERRA_OESTE: [[number, number], [number, number], [number, number], [number, number]] = [
  [-5.0049, 40.611],
  [-3.9955, 40.611],
  [-3.9955, 40.1386],
  [-5.0049, 40.1386],
]
/** La caja del relieve de la Sierra Oeste en el PMTiles de `scripts/descargar_relieve.py`: las escenas y 50 km. */
const SIERRA_OESTE_RELIEF: LonLatBox = [-5.53958, 39.70084, -3.46042, 41.04916]
/** La del relieve amplio, la caja del PMTiles: las escenas y 150 km. */
const SIERRA_OESTE_BROAD: LonLatBox = [-6.718, 38.8025, -2.282, 41.9475]
/** Km por grado de latitud, y de longitud a la latitud de la Sierra Oeste. */
const KM_LAT = 111.32
const KM_LON = KM_LAT * Math.cos((40.375 * Math.PI) / 180)

describe('hasta dónde va la cámara', () => {
  it('la huella con 30 km de margen: la cámara ve el relieve entero y no su final', () => {
    const [west, south, east, north] = cameraBounds(SIERRA_OESTE, null)
    expect((-5.0049 - west) * KM_LON).toBeCloseTo(30, 0)
    expect((east - -3.9955) * KM_LON).toBeCloseTo(30, 0)
    expect((40.1386 - south) * KM_LAT).toBeCloseTo(30, 0)
    expect((north - 40.611) * KM_LAT).toBeCloseTo(30, 0)
  })

  it('con la caja del relieve, nunca entra en los 20 km del borde en los que el detalle se funde con el amplio', () => {
    // Una caja que llega solo 40 km más allá de la huella por el oeste: su relieve entero acaba a 20 km de ella.
    const relief: LonLatBox = [-5.0049 - 40 / KM_LON, 39, -3, 42]
    const [west, south, east, north] = cameraBounds(SIERRA_OESTE, relief)
    expect((-5.0049 - west) * KM_LON).toBeCloseTo(20, 0)
    expect((east - -3.9955) * KM_LON).toBeCloseTo(30, 0)
    const [, freeSouth, , freeNorth] = cameraBounds(SIERRA_OESTE, null)
    expect([south, north]).toEqual([freeSouth, freeNorth])
  })

  it('si la caja del relieve no cubre la imagen, no la recorta: La Mierla con la de Tres Cantos llega al incendio', () => {
    // El centro de La Mierla cae en la caja de Tres Cantos (con su orla de 50 km), pero su incendio queda al noreste,
    // fuera de ella. Recortar por esos lados dejaba el incendio fuera de la cámara (15 oct).
    const laMierla: LonLat[] = [[-3.4205, 41.2628], [-2.6961, 41.2628], [-2.6961, 40.9252], [-3.4205, 40.9252]]
    const tresCantos: LonLatBox = [-4.41183, 40.09084, -2.92817, 41.16916]
    const [west, south, east, north] = cameraBounds(laMierla, tresCantos)
    const free = cameraBounds(laMierla, null)
    expect(east).toBe(free[2])
    expect(north).toBe(free[3])
    // Por el oeste y el sur la caja sí cubre la imagen: se recorta como siempre, sin entrar en ella.
    expect(west).toBe(Math.max(free[0], -4.41183 + 20 / KM_LON))
    expect(south).toBe(Math.max(free[1], 40.09084 + 20 / KM_LAT))
    expect(west).toBeLessThan(-3.4205)
    expect(south).toBeLessThan(40.9252)
  })

  it('con la caja de la Sierra Oeste, que llega 45–49 km más allá de la huella, se queda a 20 km de su borde', () => {
    const [west, south, east, north] = SIERRA_OESTE_RELIEF
    const bounds = cameraBounds(SIERRA_OESTE, SIERRA_OESTE_RELIEF)
    expect(bounds[0]).toBeCloseTo(west + 20 / KM_LON, 4)
    expect(bounds[1]).toBeCloseTo(south + 20 / KM_LAT, 4)
    expect(bounds[2]).toBeCloseTo(east - 20 / KM_LON, 4)
    expect(bounds[3]).toBeCloseTo(north - 20 / KM_LAT, 4)
  })
})

describe('el horizonte', () => {
  // A 1000 px de alto y con el campo de visión de MapLibre (36,87°), la cámara está a 1500 px del centro.
  it.each([
    [60, 500 - 1500 * Math.tan((30 * Math.PI) / 180) * 0.85],
    [80, 500 - 1500 * Math.tan((10 * Math.PI) / 180) * 0.85],
    [89, 500 - 1500 * Math.tan((0.25 * Math.PI) / 180)],
  ])('a %i° está donde lo pone MapLibre', (pitch, y) => {
    expect(horizonY(1000, pitch, 36.8699)).toBeCloseTo(y, 1)
  })

  it('en 2D queda muy por encima de la pantalla', () => {
    expect(horizonY(1000, 0, 36.8699)).toBeLessThan(-10000)
  })
})

describe('el relieve según la inclinación', () => {
  it('en vertical es plano, el mapa de 2D, y desde 20° está entero, ×2,5', () => {
    expect(reliefExaggeration(0)).toBe(0)
    expect(reliefExaggeration(20)).toBe(EXAGGERATION)
    expect(reliefExaggeration(70)).toBe(EXAGGERATION)
  })

  it('entre medias crece sin saltos, más despacio al principio y al final', () => {
    const steps = Array.from({ length: 21 }, (_, pitch) => reliefExaggeration(pitch))
    steps.slice(1).forEach((value, i) => expect(value).toBeGreaterThan(steps[i]!))
    expect(reliefExaggeration(10)).toBeCloseTo(EXAGGERATION / 2)
    expect(reliefExaggeration(1)).toBeLessThan(EXAGGERATION / 100)
  })

  it('al pararse en vertical, fuera el relieve y el centro a 0 m, a la vez', () => {
    const handlers: Record<string, () => void> = {}
    let terrain: object | null = { source: TERRAIN_SOURCE }
    let elevation = 37
    const map = {
      on: (type: string, handler: () => void) => void (handlers[type] = handler),
      off: () => {},
      getPitch: () => 0,
      getTerrain: () => terrain,
      setTerrain: (spec: object | null) => void (terrain = spec),
      getCenterElevation: () => elevation,
      setCenterElevation: (value: number) => void (elevation = value),
      getSource: () => undefined,
    } as unknown as MapLibreMap
    followPitch(map, () => {})
    handlers.moveend!()
    expect(terrain).toBeNull()
    expect(elevation).toBe(0)
  })
})

/** Una tesela del relieve tal como la ve MapLibre: su clave y su posición. */
type TerrainTile = { key: string; tileID: { canonical: { z: number; x: number; y: number } } }

/** El administrador de teselas del relieve de MapLibre, con lo que usa el índice: `_tiles`, `_renderableTilesKeys` y
 *  la búsqueda original, que recorre todas las teselas y se queda con la misma, sus antepasadas y sus descendientes. */
function fakeTerrain(tiles: Tile[]) {
  const all: Record<string, TerrainTile> = {}
  for (const [z, x, y] of tiles) all[`${z}/${x}/${y}`] = { key: `${z}/${x}/${y}`, tileID: { canonical: { z, x, y } } }
  const visited: number[] = []
  const related = (a: { z: number; x: number; y: number }, b: { z: number; x: number; y: number }) => {
    const [low, high] = a.z <= b.z ? [a, b] : [b, a]
    const dz = high.z - low.z
    return high.x >> dz === low.x && high.y >> dz === low.y
  }
  const tileManager = {
    _tiles: all,
    _renderableTilesKeys: Object.keys(all),
    _getTerrainCoordsForRegularTile(this: { _renderableTilesKeys: string[] }, tileID: TerrainTile['tileID']) {
      visited.push(this._renderableTilesKeys.length)
      const coords: Record<string, true> = {}
      for (const key of this._renderableTilesKeys) if (related(all[key]!.tileID.canonical, tileID.canonical)) coords[key] = true
      return coords
    },
  }
  const map = { terrain: { tileManager } } as unknown as MapLibreMap
  return { map, tileManager, visited }
}

describe('el índice de teselas del relieve', () => {
  // Las de una vista inclinada: z12 cerca, z11 y z10 más lejos, y una z9 al fondo.
  const terrain: Tile[] = [
    [12, 2000, 1544],
    [12, 2001, 1544],
    [12, 2000, 1545],
    [11, 1001, 772],
    [11, 999, 771],
    [10, 499, 385],
    [10, 501, 386],
    [9, 250, 192],
  ]
  // Teselas de las fuentes: una de cada caso, también una que no toca ninguna.
  const sources: Tile[] = [
    [12, 2000, 1544],
    [10, 500, 386],
    [11, 1000, 772],
    [14, 8004, 6178],
    [9, 249, 193],
    [8, 125, 96],
  ]

  it('da las mismas teselas que la búsqueda de MapLibre, mirando solo las que pueden tocarse', () => {
    const before = fakeTerrain(terrain)
    const expected = sources.map(([z, x, y]) =>
      before.tileManager._getTerrainCoordsForRegularTile({ canonical: { z, x, y } }),
    )
    const after = fakeTerrain(terrain)

    expect(indexTerrainTiles(after.map)).toBe(true)
    const got = sources.map(([z, x, y]) => after.tileManager._getTerrainCoordsForRegularTile({ canonical: { z, x, y } }))

    expect(got).toEqual(expected)
    expect(Math.max(...after.visited)).toBeLessThan(terrain.length)
    expect(after.tileManager._renderableTilesKeys).toHaveLength(terrain.length)
  })

  it('cuando MapLibre rehace la lista, el índice se rehace', () => {
    const { map, tileManager } = fakeTerrain(terrain)
    indexTerrainTiles(map)
    tileManager._renderableTilesKeys = ['10/499/385'] // otro fotograma, con otras teselas
    expect(tileManager._getTerrainCoordsForRegularTile({ canonical: { z: 12, x: 1996, y: 1543 } })).toEqual({
      '10/499/385': true,
    })
  })

  it('si MapLibre ya no tiene esa búsqueda, avisa y no toca nada', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const map = { terrain: { tileManager: {} } } as unknown as MapLibreMap
    expect(indexTerrainTiles(map)).toBe(false)
    expect(warn).toHaveBeenCalledOnce()
    warn.mockRestore()
  })
})

/** Los bytes de una tesela: lo justo para que parezca un PNG. */
const PNG = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])
const COPERNICUS = 'Copernicus DEM GLO-30: © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018'

/** Un número en el varint de PMTiles (LEB128). */
function varint(n: number): number[] {
  const bytes = []
  for (; n >= 0x80; n = Math.floor(n / 0x80)) bytes.push((n % 0x80) | 0x80)
  return [...bytes, n]
}

/** Un PMTiles v3 mínimo de relieve, como el de `scripts/descargar_relieve.py`: una tesela PNG en cada [z, x, y], sus
 *  metadatos y la caja que cubre, `bounds`. */
function pmtiles(tiles: Tile[], metadata: object, bounds: LonLatBox = [0, 0, 0, 0]): Uint8Array {
  const ids = tiles.map(([z, x, y]) => zxyToTileId(z, x, y)).sort((a, b) => a - b)
  const directory = [
    ids.length,
    ...ids.map((id, i) => id - (ids[i - 1] ?? 0)),
    ...ids.map(() => 1),
    ...ids.map(() => PNG.length),
    ...ids.map((_, i) => (i === 0 ? 1 : 0)),
  ].flatMap(varint)
  const json = new TextEncoder().encode(JSON.stringify(metadata))
  const archive = new Uint8Array(127 + directory.length + json.length + ids.length * PNG.length)
  const header = new DataView(archive.buffer)
  archive.set(new TextEncoder().encode('PMTiles'), 0)
  header.setUint8(7, 3)
  const u64 = (offset: number, value: number) => header.setBigUint64(offset, BigInt(value), true)
  u64(8, 127)
  u64(16, directory.length)
  u64(24, 127 + directory.length)
  u64(32, json.length)
  const tileData = 127 + directory.length + json.length
  u64(40, tileData)
  u64(56, tileData)
  u64(64, ids.length * PNG.length)
  for (const offset of [72, 80, 88]) u64(offset, ids.length)
  header.setUint8(96, 1)
  header.setUint8(97, 1)
  header.setUint8(98, 1)
  header.setUint8(99, 2) // PNG
  header.setUint8(100, Math.min(...tiles.map(([z]) => z)))
  header.setUint8(101, Math.max(...tiles.map(([z]) => z)))
  bounds.forEach((degrees, i) => header.setInt32(102 + 4 * i, Math.round(degrees * 1e7), true))
  archive.set(directory, 127)
  archive.set(json, 127 + directory.length)
  ids.forEach((_, i) => archive.set(PNG, tileData + i * PNG.length))
  return archive
}

/** El PMTiles de relieve de la Sierra Oeste: la tesela z10 del centro de la huella, del detalle, y su madre z9, del
 *  relieve amplio, con sus metadatos y la caja del relieve amplio. */
const RELIEF = pmtiles(
  [
    [9, 249, 193],
    [10, 499, 386],
  ],
  {
    attribution: COPERNICUS,
    encoding: 'terrarium',
    zonas: { 'sierra-oeste-2026': SIERRA_OESTE_RELIEF },
    orla_km: 50,
    fundido_km: 20,
    orla_amplia_km: 150,
  },
  SIERRA_OESTE_BROAD,
)

/** La red, en el borde: la API sirve `archive` con Range, o 404 si no hay; las teselas de relieve en línea responden
 *  con el estado `online`, o sin conexión con `null`. */
function network({ archive, online }: { archive: Uint8Array | null; online: number | null }) {
  const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const url = new URL(input instanceof Request ? input.url : String(input), location.href)
    if (url.origin === location.origin && url.pathname === '/api/terrain.pmtiles') {
      if (!archive) return new Response('No hay relieve sin conexión.', { status: 404 })
      const [start, end] = /bytes=(\d+)-(\d+)/.exec(new Headers(init?.headers).get('range') ?? '')!.slice(1).map(Number)
      const part = archive.slice(start, Math.min(end! + 1, archive.length))
      const range = `bytes ${start}-${start! + part.length - 1}/${archive.length}`
      return new Response(part, { status: 206, headers: { 'Content-Range': range } })
    }
    if (url.hostname === 'elevation-tiles-prod.s3.amazonaws.com') {
      if (online === null) throw new TypeError('Failed to fetch')
      return new Response(online === 200 ? PNG : 'Error', { status: online })
    }
    throw new Error(`Petición inesperada: ${url.href}`)
  })
  vi.stubGlobal('fetch', fetch)
  return fetch
}

/** Un análisis situado en la huella de la Sierra Oeste, con las fuentes externas `sources`. */
function located(sources: Analysis['external_sources']): Analysis {
  return {
    ...makeAnalysis(),
    external_sources: sources,
    georeference: {
      source: 'registration',
      crs: 'EPSG:32630',
      transform: [68, 0, 330000, 0, -68, 4500000],
      corners_lonlat: SIERRA_OESTE,
      residual_m: 8,
      inliers: 120,
      reference_scene: 'Sierra Oeste',
    },
  }
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('de dónde sale el relieve', () => {
  it('sin conexión, del PMTiles que sirve la API, con sus zooms, su caja y su atribución, y hasta donde su caja deja', async () => {
    network({ archive: RELIEF, online: null })
    const relief = await findRelief(located(['basemap']), new AbortController().signal)
    expect(relief?.source).toEqual({
      type: 'raster-dem',
      tiles: [`relief://${location.origin}/api/terrain.pmtiles/{z}/{x}/{y}`],
      minzoom: 9,
      maxzoom: 10,
      bounds: SIERRA_OESTE_BROAD,
      encoding: 'terrarium',
      tileSize: 256,
      attribution: COPERNICUS,
    })
    expect(relief?.bounds).toEqual(cameraBounds(SIERRA_OESTE, SIERRA_OESTE_RELIEF))
  })

  it('MapLibre pide sus teselas por el protocolo: la que tiene, y un 404 por la que no, para que use la de un zoom menor', async () => {
    network({ archive: RELIEF, online: null })
    const relief = await findRelief(located(['basemap']), new AbortController().signal)
    const tile = (z: number, x: number, y: number) =>
      reliefTile(
        { url: relief!.source.tiles![0]!.replace('{z}/{x}/{y}', `${z}/${x}/${y}`) },
        new AbortController(),
      )

    // Las de la zona: el detalle (z10) y el relieve amplio (z9), con los bytes de la tesela
    expect(new Uint8Array((await tile(10, 499, 386)).data)).toEqual(PNG)
    expect(new Uint8Array((await tile(9, 249, 193)).data)).toEqual(PNG)
    // Una z10 fuera del detalle: un 404 de MapLibre, sin datos, que no avisa en la consola
    const missing = await tile(10, 498, 386).catch((error: unknown) => error)
    expect(missing).toBeInstanceOf(AJAXError)
    expect(missing).toMatchObject({ status: 404 })
  })

  it('el PMTiles del relieve se pide sin la caché del navegador, que con Range a veces daba bytes cruzados', async () => {
    const fetch = network({ archive: RELIEF, online: null })
    const relief = await findRelief(located(['basemap']), new AbortController().signal)
    await reliefTile({ url: relief!.source.tiles![0]!.replace('{z}/{x}/{y}', '10/499/386') }, new AbortController())

    const reads = fetch.mock.calls.filter(([input]) => String(input).endsWith('/api/terrain.pmtiles'))
    expect(reads.length).toBeGreaterThan(1) // la cabecera, los metadatos y la tesela
    for (const [, init] of reads) expect(init?.cache).toBe('no-store')
  })

  it('sin el PMTiles, de las teselas en línea hasta z12, que se prueban con una de la zona', async () => {
    const fetch = network({ archive: null, online: 200 })
    const relief = await findRelief(located(['basemap']), new AbortController().signal)
    // Hasta z12: en z13–14, el DEM de AWS es el mismo de 30 m ampliado, y pintarlo costaba más al girar.
    expect(relief?.source).toMatchObject({
      type: 'raster-dem',
      tiles: ['https://elevation-tiles-prod.s3.amazonaws.com/terrarium/{z}/{x}/{y}.png'],
      encoding: 'terrarium',
      tileSize: 256,
      maxzoom: 12,
    })
    expect(relief?.source.attribution).toMatch(/Terrain Tiles/)
    expect(relief?.bounds).toEqual(cameraBounds(SIERRA_OESTE, null))
    const online = fetch.mock.calls.map(([input]) => String(input)).filter((url) => url.includes('amazonaws'))
    expect(online).toEqual(['https://elevation-tiles-prod.s3.amazonaws.com/terrarium/10/499/386.png'])
  })

  it('en la URL pública, donde esa ruta da la página de la web, se pasa a las teselas en línea', async () => {
    const page = new TextEncoder().encode('<!doctype html><html><body><div id="root"></div></body></html>')
    network({ archive: page, online: 200 })
    const relief = await findRelief(located(['basemap']), new AbortController().signal)
    expect(relief?.source).toMatchObject({ tiles: [expect.stringContaining('amazonaws')] })
  })

  it('un PMTiles de otra zona no vale: se pasa a las teselas en línea', async () => {
    const other = pmtiles([[10, 501, 385]], { zonas: { 'tres-cantos-2025': [-4.0, 40.5, -3.5, 41.0] }, fundido_km: 20 })
    network({ archive: other, online: 200 })
    const relief = await findRelief(located(['basemap']), new AbortController().signal)
    expect(relief?.source).toMatchObject({ tiles: [expect.stringContaining('amazonaws')] })
  })

  it.each([
    ['ni PMTiles ni conexión', null, null],
    ['sin PMTiles y las teselas en línea con un error', null, 503],
  ])('%s: sin relieve', async (_case, archive, online) => {
    network({ archive, online })
    expect(await findRelief(located(['basemap']), new AbortController().signal)).toBeNull()
  })

  it('si ninguna fuente responde, a los 5 s de cada una, sin relieve: el botón 3D y la presentación no esperan más', async () => {
    vi.useFakeTimers()
    vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>(() => {})))
    const finding = findRelief(located(['basemap']), new AbortController().signal)
    await vi.advanceTimersByTimeAsync(2 * PROBE_TIMEOUT_MS)
    await expect(finding).resolves.toBeNull()
    vi.useRealTimers()
  })

  it('sin `basemap` entre las fuentes externas, sin relieve y sin pedir nada', async () => {
    const fetch = network({ archive: RELIEF, online: 200 })
    expect(await findRelief(located(['reference_library', 'ems']), new AbortController().signal)).toBeNull()
    expect(fetch).not.toHaveBeenCalled()
  })
})

/** Lo que el relieve usa del mapa de MapLibre, que necesita WebGL: apunta las fuentes, las capas en su orden y hasta
 *  dónde va la cámara. */
function fakeMap(layers: string[]) {
  const sources: Record<string, SourceSpecification> = {}
  const added: Record<string, LayerSpecification> = {}
  const order = [...layers]
  let maxBounds: unknown = null
  const map = {
    addSource: (id: string, source: SourceSpecification) => {
      sources[id] = source
    },
    addLayer: (layer: LayerSpecification, beforeId?: string) => {
      added[layer.id] = layer
      order.splice(beforeId === undefined ? order.length : order.indexOf(beforeId), 0, layer.id)
    },
    getLayersOrder: () => [...order],
    setMaxBounds: (bounds: unknown) => {
      maxBounds = bounds
    },
  }
  return { map: map as unknown as MapLibreMap, sources, added, order, maxBounds: () => maxBounds }
}

describe('el relieve en el mapa', () => {
  const relief = {
    source: {
      type: 'raster-dem',
      tiles: ['relief://x/{z}/{x}/{y}'],
      minzoom: 0,
      maxzoom: 12,
      encoding: 'terrarium',
    } as RasterDEMSourceSpecification,
    bounds: cameraBounds(SIERRA_OESTE, SIERRA_OESTE_RELIEF),
  }

  it('el sombreado va justo encima del fondo neutro, debajo de la ortofoto y de todo lo demás, con la luz fija al mapa', () => {
    const { map, sources, added, order, maxBounds } = fakeMap(['background', 'basemap', 'image-true_color'])

    addRelief(map, relief)

    expect(sources[TERRAIN_SOURCE]).toEqual(relief.source)
    // El sombreado, con otra fuente de las mismas teselas (MapLibre avisa si comparte la del relieve, que se ve peor),
    // hasta z10, el detalle del relieve de la maqueta: más cerca, MapLibre la amplía
    expect(sources[RELIEF_SHADE]).toEqual({ ...relief.source, maxzoom: 10 })
    expect(order).toEqual(['background', RELIEF_SHADE, 'basemap', 'image-true_color'])
    expect(added[RELIEF_SHADE]).toMatchObject({
      type: 'hillshade',
      source: RELIEF_SHADE,
      paint: { 'hillshade-illumination-anchor': 'map' },
    })
    expect(maxBounds()).toEqual(relief.bounds)
  })

  it('aunque la ortofoto aún no esté: el sombreado queda encima del fondo neutro', () => {
    const { map, order } = fakeMap(['background', 'image-true_color', 'burned-area-fill'])
    addRelief(map, relief)
    expect(order).toEqual(['background', RELIEF_SHADE, 'image-true_color', 'burned-area-fill'])
  })
})

// --- La altura del relieve para la cámara -------------------------------------------------------------------------

describe('el relieve de z10 en el navegador, para la línea de visión y el centro de la cámara', () => {
  it('Terrarium: (R · 256 + G + B / 256) − 32768 m', () => {
    const rgba = new Uint8ClampedArray([128, 0, 0, 255, 131, 232, 128, 255, 127, 255, 0, 255])
    expect([...terrariumHeights(rgba)]).toEqual([0, 1000.5, -1])
  })

  /** La tesela de z10 que tiene la Sierra Oeste, y un punto en el centro de su píxel (`col`, `row`) o entre dos. */
  const TILE: Tile = [10, 499, 386]
  const at = (col: number, row: number): LonLat => {
    const n = 256 * 2 ** TILE[0]
    const x = (TILE[1] * 256 + col + 0.5) / n
    const y = (TILE[2] * 256 + row + 0.5) / n
    return [x * 360 - 180, (Math.atan(Math.sinh(Math.PI * (1 - 2 * y))) * 180) / Math.PI]
  }
  /** Una tesela en rampa: cada columna, 10 m más alta que la anterior. */
  const ramp = () => Float32Array.from({ length: 256 * 256 }, (_, i) => (i % 256) * 10)

  it('lee cada tesela una vez y da la altura con la interpolación de MapLibre, en el centro de cada píxel', async () => {
    const read = vi.fn(async (tile: Tile) => (tile.join() === TILE.join() ? ramp() : null))
    const dem = new DemTiles(read)
    expect(dem.height(at(100, 100))).toBeNull()
    await dem.load([at(100, 100), at(120, 30)])
    await dem.load([at(100, 100)])
    expect(read).toHaveBeenCalledTimes(1)
    expect(dem.height(at(100, 100))).toBeCloseTo(1000, 3)
    expect(dem.height(at(100.5, 100))).toBeCloseTo(1005, 3)
  })

  it('donde no hay tesela, 0 m', async () => {
    const dem = new DemTiles(async () => null)
    await dem.load([at(10, 10)])
    expect(dem.height(at(10, 10))).toBe(0)
  })

  it('donde falta la de z10, la de z9 o la de z8: el relieve sin conexión solo tiene z10–z12 cerca de las escenas', async () => {
    // La tesela de z9 que tiene a la de z10, en rampa: a la columna 100 de la de z10 le toca la 50 (+ la mitad de su
    // columna, por ser la de la izquierda: 499 es impar) de la de z9.
    const read = vi.fn(async ([z]: Tile) => (z === 9 ? ramp() : null))
    const dem = new DemTiles(read)
    await dem.load([at(100, 100)])
    expect(read.mock.calls.map(([tile]) => tile[0])).toEqual([10, 9])
    expect(dem.height(at(100, 100))).toBeCloseTo((128 + 100 / 2) * 10 - 2.5, 0)
  })
})

describe('la altura del suelo bajo un punto', () => {
  const dem = { height: () => 400 }
  /** Un mapa con el relieve puesto a la exageración `exaggeration`, que da `drawn` (ya exagerada). */
  const relief = (drawn: number | null, exaggeration = EXAGGERATION) =>
    ({
      getTerrain: () => ({ source: TERRAIN_SOURCE }),
      terrain: { exaggeration },
      queryTerrainElevation: () => drawn,
    }) as unknown as MapLibreMap

  it('la de MapLibre, sin exagerar, si ya tiene la tesela', () => {
    expect(groundAt(relief(1250), dem, [-4.5, 40.3])).toBe(500)
  })

  it('mientras no la tiene (da 0, no null), la del relieve de z10', () => {
    expect(groundAt(relief(0), dem, [-4.5, 40.3])).toBe(400)
  })

  it('con el relieve a medias (por debajo de 20°) o sin él, la del relieve de z10; sin nada, 0 m', () => {
    expect(groundAt(relief(600, 1.2), dem, [-4.5, 40.3])).toBe(400)
    const flat = { getTerrain: () => null, terrain: null, queryTerrainElevation: () => null } as unknown as MapLibreMap
    expect(groundAt(flat, dem, [-4.5, 40.3])).toBe(400)
    expect(groundAt(flat, null, [-4.5, 40.3])).toBe(0)
  })
})

describe('al llegar a lo elegido, el centro se asienta en el relieve ya pintado', () => {
  function arrived({ pitch = 60, elevation = 0, terrain = true } = {}) {
    return {
      getTerrain: () => (terrain ? { source: TERRAIN_SOURCE } : null),
      getPitch: () => pitch,
      getCenter: () => ({ lng: -4.5, lat: 40.3 }),
      getCenterElevation: () => elevation,
    } as unknown as MapLibreMap
  }

  it('en 3D, a la altura del suelo bajo el centro, con la exageración del relieve', () => {
    expect(settleTarget(arrived({ elevation: 900 }), () => 800)).toBe(800 * EXAGGERATION)
  })

  it('si ya está casi (menos de 40 m), en 2D o sin relieve, no se mueve', () => {
    for (const options of [{ elevation: 800 * EXAGGERATION - 30 }, { pitch: 0 }, { terrain: false }])
      expect(settleTarget(arrived(options), () => 800)).toBeNull()
  })
})

describe('al pararse, el centro pasa al relieve sin mover la cámara', () => {
  /** La transformación de MapLibre 6.14: `recalculateZoomAndCenter` deja el centro sobre el relieve bajo el centro de
   *  la vista con la cámara donde está, y cambia el zoom a juego (aquí, de mentira: el suelo a 1.242 m, 300 m más allá). */
  interface FakeTransform {
    center: { lng: number; lat: number }
    zoom: number
    elevation: number
    clone(): FakeTransform
    recalculateZoomAndCenter(): void
  }
  function moved({ pitch = 60, elevation = 2432, terrain = true } = {}) {
    const transform: FakeTransform = {
      center: { lng: -4.5, lat: 40.3 },
      zoom: 13,
      elevation,
      clone() {
        return { ...transform, center: { ...transform.center } }
      },
      recalculateZoomAndCenter(this: FakeTransform) {
        this.center = { lng: -4.503, lat: 40.302 }
        this.elevation = 1242
        this.zoom = 13.4
      },
    }
    return {
      terrain: terrain ? {} : null,
      transform,
      getPitch: () => pitch,
      getCenterElevation: () => elevation,
    }
  }

  it('en 3D, el centro y su altura sobre el relieve y el zoom que deja la vista igual, sin tocar el mapa', () => {
    const map = moved()
    expect(centerOnTerrain(map)).toEqual({ center: [-4.503, 40.302], zoom: 13.4, elevation: 1242 })
    expect(map.transform.elevation).toBe(2432)
  })

  it('si ya está (menos de 1 m), en 2D, sin relieve o sin la transformación de MapLibre, nada', () => {
    for (const options of [{ elevation: 1242.5 }, { pitch: 0 }, { terrain: false }])
      expect(centerOnTerrain(moved(options))).toBeNull()
    expect(centerOnTerrain({ ...moved(), transform: undefined })).toBeNull()
  })
})
