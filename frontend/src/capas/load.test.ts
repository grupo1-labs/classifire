import { describe, expect, it } from 'vitest'

import {
  loadPrecomputedLayers,
  loadPropagation,
  loadRoads,
  loadTimeline,
  loadWind,
  type Fetch,
  type Propagation,
  type Roads,
  type Timeline,
  precomputedLayerUrls,
} from '.'

const json = (body: unknown) => new Response(JSON.stringify(body), { headers: { 'Content-Type': 'application/json' } })
const missing = () => new Response('Not Found', { status: 404 })

const roads: Roads = {
  analysis_id: 'a1',
  attribution: '© colaboradores de OpenStreetMap (ODbL)',
  near_active_fire_m: 500,
  roads: [],
  unnamed: null,
}

const grid = { lats: [40.2, 40.4], lons: [-4.6, -4.4], paso: 0.2, fuente: 'ECMWF IFS (Open-Meteo)', utc: '11:15' }
const field = { u: [1, 2, 3, 4], v: [0, 0, 0, 0] }

const propagation: Propagation = {
  analysis_id: 'a1',
  zone: 'sierra-oeste-2026',
  fuel_source: 'worldcover',
  attribution: 'Combustible: ESA WorldCover',
  start_utc: '2026-07-26T11:15:00+00:00',
  seconds: 9.8,
  hours: [3],
  k: { low: 0.5477, central: 0.8017, high: 0.8888 },
  reaches_edge: false,
  new_area_ha: { '3': { low: 976, central: 1631, high: 1889 } },
  isochrones: { type: 'FeatureCollection', features: [] },
  bands: {
    corners_lonlat: [
      [-4.9, 40.6],
      [-4.0, 40.6],
      [-4.0, 40.1],
      [-4.9, 40.1],
    ],
    images: { '3': 'propagacion-3h.png' },
  },
  settlements: [{ name: 'Costa de Madrid', lonlat: [-4.3, 40.4], arrival_min: 473 }],
  wind: { '3': { ...grid, utc: '14:15', suelo: field, alto: field } },
  ems_contrast: null,
}

const timeline: Timeline = {
  source: 'Nuestro análisis de cada escena Sentinel-2 de la Sierra Oeste',
  corners_lonlat: propagation.bands.corners_lonlat,
  days: [
    {
      date: '2026-07-16',
      measures: {
        burned_area: { value: 478, unit: 'ha', range: [327, 741], bound: null },
        active_fire: { value: 8.8, unit: 'ha', range: [3.3, 15.2], bound: null },
        smoke: { value: 0, unit: 'ha', range: [0, 0], bound: null },
      },
      images: {
        true_color: 'true_color-2026-07-16.webp',
        burned_area: 'burned_area-2026-07-16.png',
        active_fire: 'active_fire-2026-07-16.png',
        smoke: 'smoke-2026-07-16.png',
      },
      wind: { ...grid, utc: '11:00', suelo: field, alto: field },
    },
  ],
  lines: { type: 'FeatureCollection', features: [] },
}

describe('las capas precalculadas de un par', () => {
  it('van en la carpeta del par, en public/capas/', () => {
    expect(precomputedLayerUrls('avila-madrid-2026-07-26')).toEqual({
      roads: '/capas/avila-madrid-2026-07-26/carreteras.json',
      wind: '/capas/avila-madrid-2026-07-26/viento.json',
      propagation: '/capas/avila-madrid-2026-07-26/propagacion.json',
      timeline: '/capas/avila-madrid-2026-07-26/tiempo/tiempo.json',
    })
  })

  it('cada una, como la escribe el script', async () => {
    expect(await loadRoads('/capas/x/carreteras.json', async () => json(roads))).toEqual(roads)
    const wind = { analysis_id: 'a1', ...grid, suelo: field, alto: field }
    expect(await loadWind('/capas/x/viento.json', async () => json(wind))).toEqual(wind)
  })

  it('null si el par no la tiene: sin el archivo, con la página de la web en su lugar o sin red', async () => {
    const url = '/capas/x/carreteras.json'
    expect(await loadRoads(url, async () => missing())).toBeNull()
    // El servidor de desarrollo de Vite contesta con la página de la web, y un 200, a lo que no existe
    const page: Fetch = async () =>
      new Response('<!doctype html><html></html>', { headers: { 'Content-Type': 'text/html' } })
    expect(await loadRoads(url, page)).toBeNull()
    expect(
      await loadRoads(url, async () => {
        throw new TypeError('Failed to fetch')
      }),
    ).toBeNull()
  })

  it('null si el archivo es de otra capa o está mal', async () => {
    expect(await loadWind('/capas/x/viento.json', async () => json(roads))).toBeNull()
    expect(await loadPropagation('/capas/x/propagacion.json', async () => json(roads))).toBeNull()
    expect(await loadTimeline('/capas/x/tiempo/tiempo.json', async () => json(roads))).toBeNull()
    const withoutImages = { ...timeline, days: [{ ...timeline.days[0], images: undefined }] }
    expect(await loadTimeline('/capas/x/tiempo/tiempo.json', async () => json(withoutImages))).toBeNull()
  })

  it('sus imágenes, con la ruta desde la web, al lado de su archivo', async () => {
    const p = await loadPropagation('/capas/x/propagacion.json', async () => json(propagation))
    expect(p?.bands.images).toEqual({ '3': '/capas/x/propagacion-3h.png' })
    const t = await loadTimeline('/capas/x/tiempo/tiempo.json', async () => json(timeline))
    expect(t?.days[0]?.images).toEqual({
      true_color: '/capas/x/tiempo/true_color-2026-07-16.webp',
      burned_area: '/capas/x/tiempo/burned_area-2026-07-16.png',
      active_fire: '/capas/x/tiempo/active_fire-2026-07-16.png',
      smoke: '/capas/x/tiempo/smoke-2026-07-16.png',
    })
  })

  it('las cuatro a la vez; las que el par no tiene, en null', async () => {
    const asked: string[] = []
    const capas = await loadPrecomputedLayers('x', async (url) => {
      asked.push(url)
      return url.endsWith('carreteras.json') ? json(roads) : missing()
    })
    expect(asked.sort()).toEqual([
      '/capas/x/carreteras.json',
      '/capas/x/propagacion.json',
      '/capas/x/tiempo/tiempo.json',
      '/capas/x/viento.json',
    ])
    expect(capas).toEqual({ roads, wind: null, propagation: null, timeline: null })
  })
})
