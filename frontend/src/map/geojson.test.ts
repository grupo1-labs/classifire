// @vitest-environment jsdom
import { act, createElement } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { Analysis, Feature, Layer, LayerKind, LayerMeasures, Level, Measure, Reason } from '@/api/types'
import { makeAnalysis, makeLayer } from '@/viewer/fixtures'

import { ExportGeoJson } from './ExportGeoJson'
import { analysisGeoJson, type LevelFeature } from './geojson'

type Ring = [number, number][]
type Component = LayerMeasures['components'][number]

const ha = (value: number, min: number, max: number): Measure => ({
  value,
  unit: 'ha',
  range: [min, max],
  bound: null,
})

/** Un cuadrado en lon/lat, desde su esquina noroeste. En sentido horario, como sale el exterior de los contornos en
 *  lon/lat del contrato: la imagen va con la y hacia abajo. */
function square(west: number, north: number, side: number): Ring {
  const [east, south] = [west + side, north - side]
  return [
    [west, north],
    [east, north],
    [east, south],
    [west, south],
    [west, north],
  ]
}

/** Una zona del contrato: los polígonos de un nivel con unos mismos motivos. */
const zone = (level: Level, reasons: Reason[], polygons: Ring[][]): Feature => ({
  type: 'Feature',
  geometry: { type: 'MultiPolygon', coordinates: polygons },
  properties: { level, reasons },
})

/** Un trozo con su área y su centro en lon/lat. */
const piece = (area: Measure, lonlat: [number, number]): Component => ({
  area,
  centroid_px: [0, 0],
  centroid_lonlat: lonlat,
  bbox_px: [0, 0, 1, 1],
})

/** Una capa con sus zonas en lon/lat y sus medidas: `by_level`, el área acumulada de cada nivel, del más seguro al
 *  menos, y los trozos más grandes de los `count` que tiene. */
function layer(
  kind: LayerKind,
  zones: Feature[],
  byLevel: Array<[Level, Measure]>,
  components: Component[] = [],
  count = components.length,
): Layer {
  const base = makeLayer(kind, [])
  const area = byLevel.at(-1)![1]
  return {
    ...base,
    contours: { pixel: base.contours!.pixel, lonlat: { type: 'FeatureCollection', features: zones } },
    measures: {
      area,
      perimeter: { value: 1000, unit: 'm', range: null, bound: 'lower' },
      by_level: byLevel.map(([level, measure]) => ({ level, area: measure })),
      component_count: count,
      components,
    },
  }
}

const burned = layer(
  'burned_area',
  [
    zone('high', [], [[square(-4.3, 40.41, 0.01)]]),
    zone('nominal', [], [[square(-4.28, 40.41, 0.01)]]),
    zone('nominal', ['gap_filled'], [[square(-4.26, 40.41, 0.01)]]),
  ],
  [
    ['high', ha(6714, 3872, 9993)],
    ['nominal', ha(14439, 13036, 15968)],
  ],
  [piece(ha(8581, 8031, 9118), [-4.64, 40.39]), piece(ha(2518, 2285, 2741), [-4.31, 40.29])],
  1513,
)

const fire = layer(
  'active_fire',
  [
    zone('high', [], [[square(-4.31, 40.35, 0.001)]]),
    zone('nominal', ['growth_only'], [[square(-4.309, 40.35, 0.001)]]),
    zone('low', ['clipped'], [[square(-4.308, 40.35, 0.001)]]),
  ],
  // Las áreas de fuego del 24 jul (`geotiff-8bit`), tal como salen del contrato.
  [
    ['high', ha(66.96000000000001, 22.400000000000002, 151.20000000000002)],
    ['nominal', ha(95.56, 34.84, 195.64000000000001)],
    ['low', ha(154.68, 71.24, 263.24)],
  ],
)

/** Un análisis situado en el mapa por el registro, con la fecha de la imagen. */
function located(layers: Layer[]): Analysis {
  return {
    ...makeAnalysis(layers),
    scale_m: 20,
    georeference: {
      source: 'registration',
      crs: 'EPSG:32630',
      transform: [20, 0, 380000, 0, -20, 4480000],
      corners_lonlat: [
        [-4.4, 40.5],
        [-4.2, 40.5],
        [-4.2, 40.3],
        [-4.4, 40.3],
      ],
      residual_m: 8.5,
      inliers: 120,
      reference_scene: 'Sierra Oeste',
    },
    acquisition_date: { value: '2026-07-24', source: 'declared' },
  }
}

const polygons = (analysis: Analysis) =>
  analysisGeoJson(analysis).features.filter((f): f is LevelFeature => f.geometry.type === 'MultiPolygon')

/** La esquina noroeste de cada polígono: lo identifica sin depender del sentido de sus anillos. */
const northwest = (coordinates: Ring[][]) =>
  coordinates.map(([exterior]) => [
    Math.min(...exterior!.map(([lon]) => lon)),
    Math.max(...exterior!.map(([, lat]) => lat)),
  ])

describe('el GeoJSON del análisis', () => {
  it('una feature por capa y nivel, de abajo arriba como en el mapa, con su área acumulada en ha, su horquilla y sus motivos', () => {
    const smoke = makeLayer('smoke', [], false) // no aplica: no sale
    expect(polygons(located([fire, smoke, burned])).map((f) => f.properties)).toEqual([
      {
        layer: 'burned_area',
        level: 'nominal',
        label: 'Área quemada: probable o posible',
        area_ha: 14439,
        area_min_ha: 13036,
        area_max_ha: 15968,
        reasons: ['gap_filled'],
      },
      {
        layer: 'burned_area',
        level: 'high',
        label: 'Área quemada: probable',
        area_ha: 6714,
        area_min_ha: 3872,
        area_max_ha: 9993,
        reasons: [],
      },
      {
        layer: 'active_fire',
        level: 'low',
        label: 'Fuego activo: alto, medio o bajo',
        area_ha: 154.68,
        area_min_ha: 71.24,
        area_max_ha: 263.24,
        reasons: ['growth_only', 'clipped'],
      },
      {
        layer: 'active_fire',
        level: 'nominal',
        label: 'Fuego activo: alto o medio',
        area_ha: 95.56,
        area_min_ha: 34.84,
        area_max_ha: 195.64,
        reasons: ['growth_only'],
      },
      {
        layer: 'active_fire',
        level: 'high',
        label: 'Fuego activo: alto',
        area_ha: 66.96,
        area_min_ha: 22.4,
        area_max_ha: 151.2,
        reasons: [],
      },
    ])
  })

  it('la geometría de un nivel es la de su área: sus zonas y las de los niveles más seguros', () => {
    const [possible, probable] = polygons(located([burned]))
    expect(northwest(possible!.geometry.coordinates)).toEqual([
      [-4.3, 40.41],
      [-4.28, 40.41],
      [-4.26, 40.41],
    ])
    expect(northwest(probable!.geometry.coordinates)).toEqual([[-4.3, 40.41]])
  })

  it('los anillos van como pide RFC 7946: el exterior en sentido antihorario y los agujeros en sentido horario', () => {
    const clockwise: Ring = [
      [-4.3, 40.41],
      [-4.29, 40.41],
      [-4.29, 40.4],
      [-4.3, 40.4],
      [-4.3, 40.41],
    ]
    const holeCounterclockwise: Ring = [
      [-4.297, 40.407],
      [-4.297, 40.403],
      [-4.293, 40.403],
      [-4.293, 40.407],
      [-4.297, 40.407],
    ]
    const counterclockwise: Ring = [
      [-4.28, 40.41],
      [-4.28, 40.4],
      [-4.27, 40.4],
      [-4.27, 40.41],
      [-4.28, 40.41],
    ]
    const smoke = layer(
      'smoke',
      [zone('nominal', [], [[clockwise, holeCounterclockwise], [counterclockwise]])],
      [['nominal', ha(20, 18, 22)]],
    )
    const analysis = located([smoke])
    const before = structuredClone(analysis)
    const [feature] = polygons(analysis)
    // El análisis no cambia: el mapa dibuja esos mismos anillos.
    expect(analysis).toEqual(before)
    expect(feature!.geometry.coordinates).toEqual([
      [
        [
          [-4.3, 40.41],
          [-4.3, 40.4],
          [-4.29, 40.4],
          [-4.29, 40.41],
          [-4.3, 40.41],
        ],
        [
          [-4.297, 40.407],
          [-4.293, 40.407],
          [-4.293, 40.403],
          [-4.297, 40.403],
          [-4.297, 40.407],
        ],
      ],
      [counterclockwise],
    ])
  })

  it('sin lo que trae la georreferencia (lon/lat, hectáreas, horquillas) falla en voz alta: no exporta a medias', () => {
    const smoke = (byLevel: Array<[Level, Measure]>) =>
      layer('smoke', [zone('nominal', [], [[square(-4.3, 40.41, 0.01)]])], byLevel)
    const pixels = smoke([['nominal', { value: 50, unit: 'px2', range: [40, 60], bound: null }]])
    expect(() => analysisGeoJson(located([pixels]))).toThrow(/en hectáreas/)
    const loose = smoke([['nominal', { value: 50, unit: 'ha', range: null, bound: null }]])
    expect(() => analysisGeoJson(located([loose]))).toThrow(/la horquilla/)
    const ok = smoke([['nominal', ha(20, 18, 22)]])
    const flat = { ...ok, contours: { ...ok.contours!, lonlat: null } }
    expect(() => analysisGeoJson(located([flat]))).toThrow(/los contornos en lon\/lat/)
    const lost = { ...piece(ha(5, 4, 6), [0, 0]), centroid_lonlat: null }
    const unplaced = { ...ok, measures: { ...ok.measures!, components: [lost] } }
    expect(() => analysisGeoJson(located([unplaced]))).toThrow(/el centro en lon\/lat/)
    expect(() => analysisGeoJson(makeAnalysis([ok]))).toThrow(/la georreferencia/)
  })

  it('la colección lleva el id del análisis, la fecha de la imagen y el origen y el residuo de la georreferencia', () => {
    const registered = located([burned])
    expect(analysisGeoJson(registered).analysis).toEqual({
      id: '0123456789abcdef',
      acquisition_date: '2026-07-24',
      georeference: { source: 'registration', residual_m: 8.5 },
    })
    const fromFile: Analysis = {
      ...registered,
      georeference: { ...registered.georeference!, source: 'file', residual_m: null, inliers: null },
      acquisition_date: null,
    }
    expect(analysisGeoJson(fromFile).analysis).toEqual({
      id: '0123456789abcdef',
      acquisition_date: null,
      georeference: { source: 'file', residual_m: null },
    })
  })

  it('un punto por cada trozo que lista el contrato, en su centro, con su capa, su área y su horquilla', () => {
    const points = analysisGeoJson(located([burned])).features.filter((f) => f.geometry.type === 'Point')
    expect(points).toEqual([
      {
        type: 'Feature',
        geometry: { type: 'Point', coordinates: [-4.64, 40.39] },
        properties: {
          layer: 'burned_area',
          label: 'Área quemada: trozo 1 de 1.513',
          area_ha: 8581,
          area_min_ha: 8031,
          area_max_ha: 9118,
        },
      },
      {
        type: 'Feature',
        geometry: { type: 'Point', coordinates: [-4.31, 40.29] },
        properties: {
          layer: 'burned_area',
          label: 'Área quemada: trozo 2 de 1.513',
          area_ha: 2518,
          area_min_ha: 2285,
          area_max_ha: 2741,
        },
      },
    ])
  })
})

describe('el botón «Descargar GeoJSON»', () => {
  let root: Root
  let page: HTMLElement

  beforeEach(() => {
    vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
    page = document.body.appendChild(document.createElement('div'))
    root = createRoot(page)
  })

  afterEach(() => {
    act(() => root.unmount())
    page.remove()
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  const show = (analysis: Analysis) => act(() => root.render(createElement(ExportGeoJson, { analysis })))
  const button = () => [...page.querySelectorAll('button')].find((b) => b.textContent === 'Descargar GeoJSON')

  it('sin georreferencia no hay botón', () => {
    show(makeAnalysis([makeLayer('burned_area', ['high'])]))
    expect(page.querySelectorAll('button')).toHaveLength(0)
  })

  it('con georreferencia, descarga el GeoJSON del análisis, con su identificador en el nombre', async () => {
    // El navegador, en su frontera: jsdom no crea URL de objetos ni descarga enlaces.
    const blobs: Blob[] = []
    const createObjectURL = (blob: Blob) => (blobs.push(blob), 'blob:geojson')
    vi.stubGlobal('URL', Object.assign(class extends URL {}, { createObjectURL, revokeObjectURL: vi.fn() }))
    const downloads: Array<{ name: string; href: string }> = []
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      downloads.push({ name: this.download, href: this.getAttribute('href')! })
    })
    show(located([burned]))
    vi.useFakeTimers({ toFake: ['setTimeout'] })
    act(() => button()!.click())
    expect(downloads).toEqual([{ name: 'incendio-0123456789abcdef.geojson', href: 'blob:geojson' }])
    // La URL vive un rato: revocarla en el mismo turno que el clic puede cortar la descarga.
    expect(URL.revokeObjectURL).not.toHaveBeenCalled()
    vi.advanceTimersByTime(60_000)
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:geojson')
    vi.useRealTimers()
    expect(blobs[0]!.type).toBe('application/geo+json')
    const file = JSON.parse(await blobs[0]!.text()) as { type: string; analysis: { id: string }; features: unknown[] }
    expect(file.type).toBe('FeatureCollection')
    expect(file.analysis.id).toBe('0123456789abcdef')
    expect(file.features).toHaveLength(4)
  })

  it('si el análisis no se puede exportar, lo dice junto al botón y no descarga nada', () => {
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click')
    show(located([{ ...burned, contours: { ...burned.contours!, lonlat: null } }]))
    act(() => button()!.click())
    expect(click).not.toHaveBeenCalled()
    expect(page.querySelector('[role="alert"]')?.textContent).toMatch(/^No se puede exportar: .*contornos en lon\/lat/)
  })
})
