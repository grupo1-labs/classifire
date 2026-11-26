import { describe, expect, it } from 'vitest'

import type { Analysis, Contours, Layer, Level, Measure, NewBurnedArea } from '@/api/types'
import { makeAnalysis, makeContextLayer, makeLayer } from '@/viewer/fixtures'
import { DATA_COLOR, DATA_FILL, FILL_ALPHA, MAP_SMOKE_ALPHA } from '@/viewer/styles'

import { distanceRings, gridLines, mainFireBounds, mapGroups, mapLayers } from './mapLayers'

/** Unos contornos en píxeles, con los mismos en lon/lat: 0,001° por píxel desde (−4, 40). */
function withLonLat(pixel: Contours['pixel']): Contours {
  const toLonLat = ([x, y]: [number, number]): [number, number] => [-4 + x / 1000, 40 - y / 1000]
  const features = pixel.features.map((f) => ({
    ...f,
    geometry: { ...f.geometry, coordinates: f.geometry.coordinates.map((p) => p.map((ring) => ring.map(toLonLat))) },
  }))
  return { pixel, lonlat: { ...pixel, features } }
}

/** Una capa del fixture, con sus contornos también en lon/lat. */
function lonLatLayer(kind: Layer['kind'], levels: Level[]): Layer {
  const layer = makeLayer(kind, levels)
  return { ...layer, contours: withLonLat(layer.contours!.pixel) }
}

/** Un análisis situado con esa misma afín, la imagen de 10 × 8 px del fixture: lo quemado, el humo y el fuego (alto y
 *  bajo). */
const located: Analysis = {
  ...makeAnalysis([
    lonLatLayer('burned_area', ['high', 'nominal']),
    lonLatLayer('smoke', ['nominal']),
    lonLatLayer('active_fire', ['high', 'low']),
  ]),
  scale_m: 85,
  georeference: {
    source: 'file',
    crs: 'EPSG:4326',
    transform: [0.001, 0, -4, 0, -0.001, 40],
    corners_lonlat: [
      [-4, 40],
      [-3.99, 40],
      [-3.99, 39.992],
      [-4, 39.992],
    ],
    residual_m: null,
    inliers: null,
    reference_scene: null,
  },
}
const ALL = new Set(['burned_area-test', 'smoke-test', 'active_fire-test'])
const DEFAULTS = { levels: false, opacity: 1, newArea: false }

/** Las capas de deck.gl del mapa con todo encendido, o con `options`. */
const layersOf = (analysis = located, options = {}) =>
  mapLayers(analysis, mapGroups(analysis, ALL, false), { ...DEFAULTS, ...options })
const byId = (analysis: Analysis, options: object, id: string) => {
  const layer = layersOf(analysis, options).find((l) => l.id === id)
  if (!layer) throw new Error(`Sin la capa ${id}`)
  return layer.props as unknown as Record<string, unknown>
}

/** El análisis situado con un área nueva: un cuadrado, con lo que no se vio en el mismo sitio. */
function withNewArea(): Analysis {
  const square = makeLayer('burned_area', ['high']).contours!.pixel
  const ha: Measure = { value: 1, unit: 'ha', range: [0.5, 2], bound: null }
  const newBurnedArea: NewBurnedArea = {
    previous_scene: { name: 'prueba/2026-07-23_S2A', acquisition_date: { value: '2026-07-23', source: 'file' } },
    method: 'prueba',
    contours: withLonLat(square),
    measures: { area: ha, perimeter: { ...ha, unit: 'm' }, by_level: [], component_count: 1, components: [] },
    unseen: { contours: withLonLat(square), area: ha, no_data_area: ha, cloud_area: ha },
    direction: null,
  }
  return { ...located, new_burned_area: newBurnedArea }
}

/** El análisis situado con un área nueva, el agua y la ciudad (capas de contexto). */
const withContext = (): Analysis => ({
  ...withNewArea(),
  context_layers: [makeContextLayer('water'), makeContextLayer('urban')],
})

describe('las capas de deck.gl del mapa', () => {
  it('sin los polígonos del área quemada: el mapa la pinta en una imagen, con su línea en MapLibre', () => {
    expect(mapGroups(located, ALL, false).map((g) => g.kind)).not.toContain('burned_area')
    expect(layersOf().map((l) => l.id).filter((id) => id.startsWith('burned_area'))).toEqual([])
  })

  it('de abajo arriba: las capas de contexto, el área nueva, el humo y el fuego; sin Copernicus EMS', () => {
    const options = { newArea: true, contextShown: { water: true, urban: true } }
    const ids = layersOf(withContext(), options).map((l) => l.id)
    const kinds = ids.map((id) => id.split('-')[0]!.replace(/^new/, 'new_burned_area'))
    expect([...new Set(kinds)]).toEqual(['context', 'new_burned_area', 'smoke', 'active_fire'])
    expect(ids.slice(0, 2)).toEqual(['context-water-lonlat', 'context-urban-lonlat'])
  })

  it('las capas de contexto, solo las encendidas en «Capas», que al abrir no lo están', () => {
    const contextIds = (options: object) =>
      layersOf(withContext(), options)
        .map((l) => l.id)
        .filter((id) => id.startsWith('context'))
    expect(contextIds({})).toEqual([])
    expect(contextIds({ contextShown: { urban: true } })).toEqual(['context-urban-lonlat'])
  })

  it('el área nueva, solo encendida, y pintada como la mide la prueba de daltonismo', () => {
    expect(layersOf(withNewArea()).map((l) => l.id)).not.toContain('new-burned-area')
    const area = byId(withNewArea(), { newArea: true }, 'new-burned-area')
    expect(area.getFillColor).toEqual([...DATA_COLOR.new_burned_area, DATA_FILL.new_burned_area.alpha])
    expect(area.getLineColor).toEqual([...DATA_COLOR.new_burned_area, 255])
    // En lon/lat, sus polígonos tal cual.
    const [polygon] = area.data as [number, number][][][]
    expect(polygon![0]![1]).toEqual([-3.999, 40])
  })

  it('el fuego activo, de un solo trazo como en la maqueta: todos sus niveles, con relleno, línea y halo', () => {
    const fire = byId(located, {}, 'active_fire-test')
    expect((fire.data as unknown[]).length).toBe(2) // la zona alta y la baja
    expect(fire.getFillColor).toEqual([...DATA_COLOR.active_fire, FILL_ALPHA])
    expect(fire.getLineColor).toEqual([...DATA_COLOR.active_fire, 255])
    const halo = byId(located, {}, 'active_fire-test-halo')
    expect([halo.data, halo.getLineColor]).toEqual([fire.data, [0, 0, 0, 115]])
    // Dos capas en vez de una por nivel y trazo: en 3D se pintan en cada tesela del relieve.
    expect(layersOf().filter((l) => l.id.startsWith('active_fire')).length).toBe(2)
  })

  it('al ocultar el nivel bajo, el fuego de un solo trazo se queda sin sus zonas', () => {
    const groups = mapGroups(located, ALL, true)
    const fire = mapLayers(located, groups, DEFAULTS).find((l) => l.id === 'active_fire-test')!
    expect((fire.props.data as unknown[]).length).toBe(1)
  })

  it('con «Niveles de confianza», el fuego enseña la trama y el trazo de cada nivel: el bajo, solo su línea', () => {
    const low = byId(located, { levels: true }, 'active_fire-test-low')
    expect((low.getFillColor as number[])[3]).toBeLessThan(5) // solo para tocarlo
    expect(low.getDashArray).toEqual([4, 3])
    expect(byId(located, { levels: true }, 'active_fire-test-high').getFillColor).toEqual([
      ...DATA_COLOR.active_fire,
      FILL_ALPHA,
    ])
  })

  it('el humo, solo su trama suave: sin línea y más transparente que los rellenos', () => {
    const smoke = byId(located, {}, 'smoke-test-nominal')
    expect(smoke.stroked).toBe(false)
    expect(smoke.fillPatternEnabled).toBe(true)
    expect(smoke.getFillColor).toEqual([...DATA_COLOR.smoke, MAP_SMOKE_ALPHA])
    expect(MAP_SMOKE_ALPHA).toBeLessThan(FILL_ALPHA)
  })

  it('con «Niveles de confianza», la opacidad también apaga solo los rellenos', () => {
    const options = { levels: true, opacity: 0.4 }
    const high = byId(located, options, 'active_fire-test-high')
    expect([high.getFillColor, high.getLineColor, high.opacity]).toEqual([
      [...DATA_COLOR.active_fire, 60],
      [...DATA_COLOR.active_fire, 255],
      1,
    ])
    const low = byId(located, options, 'active_fire-test-low')
    expect([(low.getFillColor as number[])[3]! < 5, low.opacity]).toEqual([true, 1])
  })

  it('la opacidad del relleno apaga los rellenos, no las líneas', () => {
    const options = { opacity: 0.4 }
    expect(byId(located, options, 'smoke-test-nominal').getFillColor).toEqual([...DATA_COLOR.smoke, 36])
    expect(byId(located, options, 'active_fire-test').getFillColor).toEqual([...DATA_COLOR.active_fire, 60])
    expect(byId(located, options, 'active_fire-test').getLineColor).toEqual([...DATA_COLOR.active_fire, 255])
    expect(byId(located, options, 'active_fire-test-halo').getLineColor).toEqual([0, 0, 0, 115])
  })

  it('la intensidad de la trama del humo atenúa solo el humo', () => {
    const options = { opacity: 1, smokeStrength: 0.5 }
    expect(byId(located, options, 'smoke-test-nominal').getFillColor).toEqual([...DATA_COLOR.smoke, 45])
    expect(byId(located, options, 'active_fire-test').getFillColor).toEqual([...DATA_COLOR.active_fire, FILL_ALPHA])
  })

  it('sin georreferencia no hay nada que dibujar', () => {
    const plain = makeAnalysis([makeLayer('smoke', ['nominal'])])
    expect(mapLayers(plain, mapGroups(plain, ALL, false), DEFAULTS)).toEqual([])
  })
})

describe('el encuadre de partida', () => {
  /** Un perímetro del incendio en lon/lat con dos partes. */
  const withFirePerimeter = (analysis: Analysis): Analysis => ({
    ...analysis,
    layers: analysis.layers.map((l) =>
      l.kind !== 'burned_area'
        ? l
        : {
            ...l,
            fire_perimeter: {
              pixel: { type: 'MultiPolygon', coordinates: [] },
              lonlat: {
                type: 'MultiPolygon',
                coordinates: [
                  [
                    [
                      [-4.5, 40.3],
                      [-4.4, 40.3],
                      [-4.4, 40.35],
                      [-4.5, 40.3],
                    ],
                  ],
                  [
                    [
                      [-4.2, 40.4],
                      [-4.1, 40.45],
                      [-4.2, 40.45],
                      [-4.2, 40.4],
                    ],
                  ],
                ],
              },
              length: { value: 1, unit: 'm', range: null, bound: null },
              parts: 2,
              outside: { value: 0, unit: 'ha', range: null, bound: null },
              method: 'prueba',
            },
          },
    ),
  })

  /** La caja, redondeada a 1e−6°. */
  const rounded = (box: ReturnType<typeof mainFireBounds>) => box?.map((p) => p.map((v) => Math.round(v * 1e6) / 1e6))

  it('es la caja del perímetro del incendio, con un 20 % de margen a cada lado', () => {
    // El perímetro va de (−4,5, 40,3) a (−4,1, 40,45): 0,4° de ancho y 0,15° de alto.
    expect(rounded(mainFireBounds(withFirePerimeter(located)))).toEqual([
      [-4.58, 40.27],
      [-4.02, 40.48],
    ])
  })

  it('sin perímetro, la del área quemada y el fuego activo, sin el humo', () => {
    // Los cuadrados del fixture, en lon/lat: de (−4, 40) a (−3,999, 39,999), con 0,0002° de margen.
    expect(rounded(mainFireBounds(located))).toEqual([
      [-4.0002, 39.9988],
      [-3.9988, 40.0002],
    ])
  })

  it('sin área quemada ni fuego activo en lon/lat, ninguna: el mapa encuadra la huella', () => {
    expect(mainFireBounds({ ...located, layers: [lonLatLayer('smoke', ['nominal'])] })).toBeNull()
  })
})

describe('la cuadrícula y los anillos de distancia', () => {
  it('la cuadrícula: una línea cada 0,1° sobre la huella, con 0,3° de margen', () => {
    const lines = gridLines([
      [-4.62, 40.48],
      [-4.31, 40.48],
      [-4.31, 40.21],
      [-4.62, 40.21],
    ]).features.map((f) => f.geometry.coordinates)
    const meridians = lines.filter(([a, b]) => a![0] === b![0]).map(([a]) => Math.round(a![0]! * 10) / 10)
    expect(meridians).toEqual([-4.9, -4.8, -4.7, -4.6, -4.5, -4.4, -4.3, -4.2, -4.1])
    const parallels = lines.filter(([a, b]) => a![1] === b![1])
    expect(parallels.map(([a]) => Math.round(a![1]! * 10) / 10)).toEqual([40, 40.1, 40.2, 40.3, 40.4, 40.5, 40.6, 40.7])
    expect(parallels[0]![0]![0]).toBeCloseTo(-4.92, 9)
  })

  /** Un fuego activo cuadrado de 1 km de lado, en lon/lat. */
  const lat = 40.3
  const mLon = 111320 * Math.cos((lat * Math.PI) / 180)
  const [w, s, e, n] = [-4.5, lat, -4.5 + 1000 / mLon, lat + 1000 / 111320]
  const square = [
    [
      [
        [w, s],
        [e, s],
        [e, n],
        [w, n],
        [w, s],
      ],
    ],
  ] as [number, number][][][]
  /** La distancia en m de un punto al cuadrado. */
  const toSquare = ([lon, la]: [number, number]) => {
    const dx = Math.max(w - lon, 0, lon - e) * mLon
    const dy = Math.max(s - la, 0, la - n) * 111320
    return Math.hypot(dx, dy)
  }

  it('una línea cerrada por anillo, a 2, 5 y 10 km del fuego activo, con el error de su malla', () => {
    const rings = distanceRings(square)
    expect(rings.features.map((f) => f.properties.km)).toEqual([2, 5, 10])
    for (const ring of rings.features) {
      const lines = ring.geometry.coordinates
      expect(lines).toHaveLength(1)
      const line = lines[0]!
      expect(line[0]).toEqual(line.at(-1))
      for (const point of line)
        expect(Math.abs(toSquare(point as [number, number]) - ring.properties.km * 1000)).toBeLessThan(150)
    }
  })

  it('sin fuego activo, sin anillos', () => {
    expect(distanceRings([]).features).toEqual([])
  })
})
