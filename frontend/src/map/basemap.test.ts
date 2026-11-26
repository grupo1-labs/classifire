// @vitest-environment jsdom
import type { LayerSpecification, Map as MapLibreMap, SourceSpecification } from 'maplibre-gl'
import { zxyToTileId } from 'pmtiles'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { Analysis } from '@/api/types'
import { makeAnalysis } from '@/viewer/fixtures'

import { addBasemap } from './basemap'
import { RELIEF_SHADE } from './ground'

const ATTRIBUTION = '© Instituto Geográfico Nacional (PNOA, CC-BY 4.0)'
/** El WMTS de PNOA del IGN en XYZ, TILEROW es la y, y TILECOL, la x. */
const IGN_TILES =
  'https://www.ign.es/wmts/pnoa-ma?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=OI.OrthoimageCoverage' +
  '&STYLE=default&TILEMATRIXSET=GoogleMapsCompatible&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}&FORMAT=image/jpeg'
/** La caja en la que se pinta la ortofoto sin conexión: la huella de `located` con 30 km de margen, la de la cámara. */
const KM_LON = 111.32 * Math.cos((40.37375 * Math.PI) / 180)
const AROUND: [number, number, number, number] = [
  -4.5035 - 30 / KM_LON,
  40.372 - 30 / 111.32,
  -4.4998 + 30 / KM_LON,
  40.3755 + 30 / 111.32,
]
/** El IGN, en la caja de la cámara: sin caja seguía hasta el horizonte. */
const IGN_SOURCE = { type: 'raster', tiles: [IGN_TILES], tileSize: 256, attribution: ATTRIBUTION, bounds: AROUND }

type Tile = [number, number, number]

/** La tesela z16 `[x, y]` y las que la contienen, desde `fromZoom`: en cada zoom hacia arriba, x e y a la mitad. */
function withParents([x, y]: [number, number], fromZoom = 0): Tile[] {
  return Array.from({ length: 17 - fromZoom }, (_, i): Tile => {
    const z = fromZoom + i
    return [z, x >> (16 - z), y >> (16 - z)]
  })
}

/** La zona del análisis de prueba: la tesela z16/31948/24721 de la Sierra Oeste, comprobada en el
 *  PMTiles y en el WMTS del IGN, y las que la contienen. Tiene la z10/499/386, comprobada también. */
const SIERRA_OESTE = withParents([31948, 24721])
/** Otra zona: Tres Cantos, con la z16/32099/24660 y la z10/501/385 del 06, desde z8, donde ya no comparte
 *  ninguna tesela con la Sierra Oeste. */
const TRES_CANTOS = withParents([32099, 24660], 8)

/** Un análisis de 10 × 8 px situado dentro de la tesela z16/31948/24721, con las fuentes externas `sources`. */
function located(sources: Analysis['external_sources']): Analysis {
  return {
    ...makeAnalysis(),
    external_sources: sources,
    georeference: {
      source: 'file',
      crs: 'EPSG:4326',
      transform: [0.00037, 0, -4.5035, 0, -0.0004375, 40.3755],
      corners_lonlat: [
        [-4.5035, 40.3755],
        [-4.4998, 40.3755],
        [-4.4998, 40.372],
        [-4.5035, 40.372],
      ],
      residual_m: null,
      inliers: null,
      reference_scene: null,
    },
  }
}

/** Los bytes de una tesela: lo justo para que parezca un JPEG. */
const JPEG = new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 0, 0, 0xff, 0xd9])
/** Lo que da un servidor de la web en una ruta que no tiene, como `vite preview`: la página de la web. */
const WEB_PAGE = new TextEncoder().encode('<!doctype html><html><body><div id="root"></div></body></html>')

/** Un número en el varint de PMTiles (LEB128). */
function varint(n: number): number[] {
  const bytes = []
  for (; n >= 0x80; n = Math.floor(n / 0x80)) bytes.push((n % 0x80) | 0x80)
  return [...bytes, n]
}

/** Un PMTiles v3 mínimo con una tesela JPEG en cada [z, x, y]: la cabecera de 127 B, el directorio raíz sin
 *  comprimir, `{}` de metadatos y las teselas, una detrás de otra. */
function pmtiles(tiles: Tile[]): Uint8Array {
  const ids = tiles.map(([z, x, y]) => zxyToTileId(z, x, y)).sort((a, b) => a - b)
  const directory = [
    ids.length,
    ...ids.map((id, i) => id - (ids[i - 1] ?? 0)),
    ...ids.map(() => 1), // una tesela por entrada
    ...ids.map(() => JPEG.length),
    ...ids.map((_, i) => (i === 0 ? 1 : 0)), // desplazamiento + 1 en la primera; 0, justo detrás de la anterior
  ].flatMap(varint)
  const metadata = new TextEncoder().encode('{}')
  const archive = new Uint8Array(127 + directory.length + metadata.length + ids.length * JPEG.length)
  const header = new DataView(archive.buffer)
  archive.set(new TextEncoder().encode('PMTiles'), 0)
  header.setUint8(7, 3)
  const u64 = (offset: number, value: number) => header.setBigUint64(offset, BigInt(value), true)
  u64(8, 127) // directorio raíz
  u64(16, directory.length)
  u64(24, 127 + directory.length) // metadatos
  u64(32, metadata.length)
  const tileData = 127 + directory.length + metadata.length
  u64(40, tileData) // sin directorios hoja
  u64(56, tileData)
  u64(64, ids.length * JPEG.length)
  for (const offset of [72, 80, 88]) u64(offset, ids.length)
  header.setUint8(96, 1) // ordenado
  header.setUint8(97, 1) // directorios sin comprimir
  header.setUint8(98, 1) // teselas sin comprimir
  header.setUint8(99, 3) // JPEG
  header.setUint8(100, Math.min(...tiles.map(([z]) => z)))
  header.setUint8(101, Math.max(...tiles.map(([z]) => z)))
  archive.set(directory, 127)
  archive.set(metadata, 127 + directory.length)
  ids.forEach((_, i) => archive.set(JPEG, tileData + i * JPEG.length))
  return archive
}

/** La zona de la Sierra Oeste en el índice de las teselas bajas de la URL pública, como en
 *  `frontend/public/fondo/zonas.json`. */
const SIERRA_OESTE_LOW = {
  zona: 'sierra-oeste-2026',
  tiles: ['/fondo/sierra-oeste-2026/{z}/{x}/{y}.webp'],
  minzoom: 9,
  maxzoom: 13,
  bounds: [-5.10329, 40.03322, -3.89671, 40.71678],
}
/** El índice, con Niebla delante: la web pone la zona que tiene el centro de la huella. */
const LOW_INDEX = {
  name: 'Ortofoto PNOA',
  attribution: ATTRIBUTION,
  zonas: [{ ...SIERRA_OESTE_LOW, zona: 'niebla-2026', bounds: [-6.99, 37.28, -6.33, 37.69] }, SIERRA_OESTE_LOW],
}

/** La red, en el borde: la API sirve `archive` con Range, o 404 si no hay. El IGN responde con el estado `ign`
 *  (200, con una tesela JPEG) o, con `null`, no hay conexión. La web sirve el índice de las teselas bajas `low` y
 *  sus teselas, su página (`'page'`, lo que da Vercel para lo que no tiene) o 404 (`null`, por defecto). Cualquier
 *  otra petición falla. */
function network({
  archive,
  ign,
  low = null,
}: {
  archive: Uint8Array | null
  ign: number | null
  low?: object | 'page' | null
}) {
  const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const url = new URL(input instanceof Request ? input.url : String(input), location.href)
    if (url.origin === location.origin && url.pathname.startsWith('/fondo/')) {
      if (low === null) return new Response('Not found', { status: 404 })
      if (low === 'page') return new Response('<!doctype html><title>La web</title>', { headers: { 'Content-Type': 'text/html' } })
      if (url.pathname === '/fondo/zonas.json') {
        return new Response(JSON.stringify(low), { headers: { 'Content-Type': 'application/json' } })
      }
      return new Response(JPEG, { headers: { 'Content-Type': 'image/webp' } })
    }
    if (url.origin === location.origin && url.pathname === '/api/basemap.pmtiles') {
      if (!archive) return new Response('No hay fondo de mapa sin conexión.', { status: 404 })
      const [start, end] = /bytes=(\d+)-(\d+)/.exec(new Headers(init?.headers).get('range') ?? '')!.slice(1).map(Number)
      const part = archive.slice(start, Math.min(end! + 1, archive.length))
      const range = `bytes ${start}-${start! + part.length - 1}/${archive.length}`
      return new Response(part, { status: 206, headers: { 'Content-Range': range } })
    }
    if (url.origin === 'https://www.ign.es') {
      if (ign === null) throw new TypeError('Failed to fetch')
      if (ign !== 200) return new Response('El servicio no está disponible.', { status: ign })
      return new Response(JPEG, { headers: { 'Content-Type': 'image/jpeg' } })
    }
    throw new Error(`Petición inesperada: ${url.href}`)
  })
  vi.stubGlobal('fetch', fetch)
  return fetch
}

/** Las teselas que se han pedido al IGN, en [z, x, y]. */
function ignRequests(fetch: ReturnType<typeof network>): number[][] {
  return fetch.mock.calls
    .map(([input]) => new URL(String(input), location.href))
    .filter((url) => url.origin === 'https://www.ign.es')
    .map((url) => ['TILEMATRIX', 'TILECOL', 'TILEROW'].map((key) => Number(url.searchParams.get(key))))
}

/** Lo que el fondo usa del mapa de MapLibre, que necesita WebGL: apunta las fuentes y el orden de las capas.
 *  `close` hace lo que `map.remove()`: avisa con el evento `remove`. */
function fakeMap(layers: string[]) {
  const sources: Record<string, SourceSpecification> = {}
  const specs: Record<string, LayerSpecification> = {}
  const order = [...layers]
  const removeListeners: (() => void)[] = []
  const map = {
    addSource: (id: string, source: SourceSpecification) => {
      sources[id] = source
    },
    addLayer: (layer: LayerSpecification, beforeId?: string) => {
      specs[layer.id] = layer
      order.splice(beforeId === undefined ? order.length : order.indexOf(beforeId), 0, layer.id)
    },
    getLayersOrder: () => [...order],
    once: (type: string, listener: () => void) => {
      if (type === 'remove') removeListeners.push(listener)
    },
  }
  const close = () => removeListeners.forEach((listener) => listener())
  return { map: map as unknown as MapLibreMap, sources, specs, order, close }
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('el fondo de mapa', () => {
  it('sin conexión, es el PMTiles local de PNOA, debajo de nuestras imágenes y con su atribución', async () => {
    const fetch = network({ archive: pmtiles(SIERRA_OESTE), ign: null })
    const { map, sources, order } = fakeMap(['background', 'image-true_color', 'image-swir'])

    await addBasemap(map, located(['basemap']))

    expect(sources.basemap).toMatchObject({
      type: 'raster',
      url: `pmtiles://${location.origin}/api/basemap.pmtiles`,
      tileSize: 256,
      attribution: ATTRIBUTION,
    })
    expect(order).toEqual(['background', 'basemap', 'image-true_color', 'image-swir'])
    expect(ignRequests(fetch)).toEqual([])
  })

  it('sin conexión, solo alrededor de la huella, en la caja de la cámara: desde lejos, la de otras zonas no flota en el horizonte', async () => {
    network({ archive: pmtiles(SIERRA_OESTE), ign: null })
    const { map, sources } = fakeMap(['background'])

    await addBasemap(map, located(['basemap']))

    const bounds = (sources.basemap as { bounds: number[] }).bounds
    bounds.forEach((degrees, i) => expect(degrees).toBeCloseTo(AROUND[i]!, 3))
  })

  it('el PMTiles se pide sin la caché del navegador, que con Range a veces daba bytes cruzados', async () => {
    const fetch = network({ archive: pmtiles(SIERRA_OESTE), ign: null })

    await addBasemap(fakeMap(['background']).map, located(['basemap']))

    const reads = fetch.mock.calls.filter(([input]) => String(input).endsWith('/api/basemap.pmtiles'))
    expect(reads.length).toBeGreaterThan(0)
    for (const [, init] of reads) expect(init?.cache).toBe('no-store')
  })

  it('si el sombreado del relieve llegó antes, va encima de él: el sombreado solo se ve fuera de la ortofoto', async () => {
    network({ archive: pmtiles(SIERRA_OESTE), ign: null })
    const { map, order } = fakeMap(['background', RELIEF_SHADE, 'image-true_color'])

    await addBasemap(map, located(['basemap']))

    expect(order).toEqual(['background', RELIEF_SHADE, 'basemap', 'image-true_color'])
  })

  it('sin el PMTiles (404), es el WMTS del IGN, que se prueba con una tesela de la zona', async () => {
    const fetch = network({ archive: null, ign: 200 })
    const { map, sources, order } = fakeMap(['background'])

    await addBasemap(map, located(['basemap']))

    expect(sources.basemap).toEqual(IGN_SOURCE)
    expect(order).toEqual(['background', 'basemap'])
    const requested = ignRequests(fetch)
    expect(requested).toHaveLength(1)
    expect(SIERRA_OESTE).toContainEqual(requested[0])
  })

  it('en la URL pública, dos fuentes: las teselas propias de la zona siempre debajo y el IGN desde z14 encima, igualado', async () => {
    // Con una sola fuente, lo que entraba en la vista al girar se quedaba sin imagen (el relieve gris) hasta que
    // llegaba la tesela del IGN. Las propias, locales, van siempre debajo: hasta z13 y ampliadas después. El IGN, con
    // `minzoom` 14 en su fuente, tampoco pide lo lejano de la vista inclinada en z12–13 (el mosaico de satélite), y
    // se iguala con el protocolo `orto://`.
    const fetch = network({ archive: null, ign: 200, low: LOW_INDEX })
    const { map, sources, specs, order } = fakeMap(['background', 'relief-shade', 'image-true_color'])

    const placed = await addBasemap(map, located(['basemap']))

    expect(sources.basemap).toEqual({
      type: 'raster',
      tiles: ['orto://sierra-oeste-2026/{z}/{x}/{y}'],
      tileSize: 256,
      minzoom: 9,
      maxzoom: 13,
      bounds: SIERRA_OESTE_LOW.bounds,
      attribution: ATTRIBUTION,
    })
    expect(sources['basemap-ign']).toEqual({
      type: 'raster',
      tiles: ['orto://sierra-oeste-2026/{z}/{x}/{y}'],
      tileSize: 256,
      minzoom: 14,
      bounds: AROUND,
      attribution: ATTRIBUTION,
    })
    expect(specs.basemap).toEqual({ id: 'basemap', type: 'raster', source: 'basemap' })
    expect(specs['basemap-ign']).toEqual({ id: 'basemap-ign', type: 'raster', source: 'basemap-ign' })
    expect(order).toEqual(['background', 'relief-shade', 'basemap', 'basemap-ign', 'image-true_color'])
    // Del IGN no se pide nada al ponerla: ni la tesela de prueba.
    expect(ignRequests(fetch)).toEqual([])
    const [, x, y] = SIERRA_OESTE[12]!
    expect(placed?.thumbnail).toBe(`${location.origin}/fondo/sierra-oeste-2026/12/${x}/${y}.webp`)
  })

  it.each([
    ['sin ellas (404)', null],
    ['si la web da su página en vez del índice', 'page' as const],
    ['si ninguna zona tiene el centro de la huella', { ...LOW_INDEX, zonas: LOW_INDEX.zonas.slice(0, 1) }],
  ])('las teselas bajas no se ponen %s: queda el IGN, en la caja de la cámara', async (_case, low) => {
    network({ archive: null, ign: 200, low })
    const { map, sources, specs, order } = fakeMap(['background'])

    await addBasemap(map, located(['basemap']))

    expect(sources.basemap).toEqual(IGN_SOURCE)
    expect(specs.basemap).not.toHaveProperty('minzoom')
    expect(sources['basemap-low']).toBeUndefined()
    expect(order).toEqual(['background', 'basemap'])
  })

  it('sin conexión, con el PMTiles local, ni se piden: ya va de z0 a z14 con la misma imagen', async () => {
    const fetch = network({ archive: pmtiles(SIERRA_OESTE), ign: null, low: LOW_INDEX })
    const { map, sources } = fakeMap(['background'])

    await addBasemap(map, located(['basemap']))

    expect(sources['basemap-low']).toBeUndefined()
    expect(fetch.mock.calls.map(([input]) => String(input))).not.toContainEqual(expect.stringContaining('/fondo/'))
  })

  it.each([
    ['un PMTiles de otra zona y el IGN → el IGN', pmtiles(TRES_CANTOS), 200, IGN_SOURCE],
    ['la página de la web en vez del PMTiles y el IGN → el IGN', WEB_PAGE, 200, IGN_SOURCE],
    ['ni PMTiles ni conexión → sin fondo', null, null, undefined],
    ['un PMTiles de otra zona y sin conexión → sin fondo', pmtiles(TRES_CANTOS), null, undefined],
    ['sin PMTiles y el IGN con un error → sin fondo', null, 503, undefined],
  ])('el orden de respaldo: %s', async (_case, archive, ign, expected) => {
    network({ archive, ign })
    const { map, sources } = fakeMap(['background'])

    await addBasemap(map, located(['basemap']))

    expect(sources.basemap).toEqual(expected)
  })

  it('sin `basemap` entre las fuentes externas, no hay fondo y no se pide nada, aunque estén los dos', async () => {
    const fetch = network({ archive: pmtiles(SIERRA_OESTE), ign: 200 })
    const { map, sources, order } = fakeMap(['background', 'image-true_color'])

    await addBasemap(map, located(['reference_library', 'ems']))

    expect(sources).toEqual({})
    expect(order).toEqual(['background', 'image-true_color'])
    expect(fetch).not.toHaveBeenCalled()
  })

  it('si el mapa se cierra mientras prueba los fondos, no le pone ninguno ni falla', async () => {
    network({ archive: pmtiles(SIERRA_OESTE), ign: 200 })
    const { map, sources, close } = fakeMap(['background'])

    const adding = addBasemap(map, located(['basemap']))
    close() // p. ej., se abre otro análisis: App monta otro mapa

    await expect(adding).resolves.toBeNull()
    expect(sources).toEqual({})
  })

  it('da su miniatura para «Fondo»: la tesela de la zona, del PMTiles o del IGN; sin fondo, ninguna', async () => {
    network({ archive: pmtiles(SIERRA_OESTE), ign: null })
    const local = await addBasemap(fakeMap(['background']).map, located(['basemap']))
    // La tesela z12 de la zona, sin red: los bytes del PMTiles, como JPEG.
    expect(local?.thumbnail).toBe(`data:image/jpeg;base64,${btoa(String.fromCharCode(...JPEG))}`)

    const fetch = network({ archive: null, ign: 200 })
    const ign = await addBasemap(fakeMap(['background']).map, located(['basemap']))
    const [z, x, y] = ignRequests(fetch)[0]!
    expect(z).toBe(12)
    expect(ign?.thumbnail).toBe(
      IGN_TILES.replace('{z}', String(z)).replace('{x}', String(x)).replace('{y}', String(y)),
    )

    network({ archive: null, ign: null })
    expect(await addBasemap(fakeMap(['background']).map, located(['basemap']))).toBeNull()
  })
})
