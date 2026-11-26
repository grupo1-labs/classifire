import { describe, expect, it } from 'vitest'

import type { Analysis, Feature, Layer, Level } from '@/api/types'

import { fireAndSmokeLayers } from '@/map/mapLayers'

import { makeAnalysis, makeLayer } from './fixtures'
import { burnedZonesAt, levelGroups, type Zone, zoneLayers } from './layers'
import { zoneText } from './tooltip'

const analysis = makeAnalysis([
  makeLayer('burned_area', ['high', 'nominal']),
  makeLayer('active_fire', ['high', 'nominal', 'low']),
  makeLayer('smoke', ['nominal']),
])
const all = new Set(analysis.layers.map((l) => l.id))

/** Un cuadrado (x0, y0)–(x1, y1) cerrado, como los anillos del contrato. */
const square = ([x0, y0, x1, y1]: [number, number, number, number]): [number, number][] => [
  [x0, y0],
  [x1, y0],
  [x1, y1],
  [x0, y1],
  [x0, y0],
]

/** Una zona de un nivel con sus motivos: sus anillos (el primero, el de fuera; los demás, sus huecos). */
const zone = (level: Level, reasons: Feature['properties']['reasons'], ...rings: [number, number][][]): Feature => ({
  type: 'Feature',
  geometry: { type: 'MultiPolygon', coordinates: [rings] },
  properties: { level, reasons },
})

/** Una capa con estas zonas en píxeles. */
function layerOf(kind: Layer['kind'], features: Feature[]): Layer {
  const layer = makeLayer(kind, ['high'])
  return { ...layer, contours: { pixel: { type: 'FeatureCollection', features }, lonlat: null } }
}

/** El análisis con sus contornos también en lon/lat: 0,001° por píxel desde (−4, 40). */
const toLonLat = ([x, y]: [number, number]): [number, number] => [-4 + x / 1000, 40 - y / 1000]
function georeferenced(analysis: Analysis): Analysis {
  return {
    ...analysis,
    layers: analysis.layers.map((layer) => {
      if (!layer.contours) return layer
      const { pixel } = layer.contours
      const features = pixel.features.map((f) => ({
        ...f,
        geometry: { ...f.geometry, coordinates: f.geometry.coordinates.map((p) => p.map((r) => r.map(toLonLat))) },
      }))
      return { ...layer, contours: { pixel, lonlat: { ...pixel, features } } }
    }),
  }
}

describe('grupos que se dibujan con deck.gl', () => {
  it('el humo debajo y el fuego encima, y dentro de cada capa el nivel alto encima; sin el área quemada', () => {
    // El área quemada va en una imagen, con sus líneas (border.ts y map/burnedAreaImage.ts).
    expect(levelGroups(analysis, all, false).map((g) => g.id)).toEqual([
      'smoke-test-nominal',
      'active_fire-test-low',
      'active_fire-test-nominal',
      'active_fire-test-high',
    ])
  })

  it('el nivel bajo se ve por defecto y, si se oculta, sigue en la lista sin verse', () => {
    expect(levelGroups(analysis, all, false).find((g) => g.level === 'low')?.visible).toBe(true)
    expect(levelGroups(analysis, all, true).find((g) => g.level === 'low')?.visible).toBe(false)
  })

  it('una capa apagada sigue en la lista, sin verse', () => {
    const groups = levelGroups(analysis, new Set(['smoke-test']), false)
    expect(groups.map((g) => [g.id, g.visible])).toEqual([
      ['smoke-test-nominal', true],
      ['active_fire-test-low', false],
      ['active_fire-test-nominal', false],
      ['active_fire-test-high', false],
    ])
  })

  it('las zonas se construyen una vez por análisis: con cualquier interruptor son los mismos datos', () => {
    const before = levelGroups(analysis, all, false)
    const after = levelGroups(analysis, new Set(), true)
    after.forEach((group, i) => expect(group.zones, group.id).toBe(before[i]?.zones))
  })

  it('un nivel partido en zonas por sus motivos es un solo grupo, y cada zona lleva los suyos', () => {
    const split = makeAnalysis([
      layerOf('active_fire', [zone('low', ['clipped'], square([0, 0, 1, 1])), zone('low', [], square([1, 0, 2, 1]))]),
    ])
    const groups = levelGroups(split, new Set(['active_fire-test']), false)
    expect(groups.map((g) => g.id)).toEqual(['active_fire-test-low'])
    expect(groups[0]?.zones.map((z) => z.reasons)).toEqual([['clipped'], []])
  })

  it('al tocar el humo no sale un nivel: es la zona potencialmente oculta', () => {
    const [smoke] = levelGroups(analysis, all, false)
    expect(zoneText(smoke!.zones[0]!)).toBe('Humo · Zona potencialmente oculta')
  })

  it('apagadas son las mismas capas de deck.gl, con los mismos datos, y solo dejan de verse', () => {
    const shown = zoneLayers(levelGroups(analysis, all, false))
    const hidden = zoneLayers(levelGroups(analysis, new Set(), false))
    expect(hidden.map((l) => l.id)).toEqual(shown.map((l) => l.id))
    hidden.forEach((layer, i) => {
      expect(layer.props.data, layer.id).toBe(shown[i]?.props.data)
      expect([layer.props.visible, shown[i]?.props.visible], layer.id).toEqual([false, true])
    })
  })
})

describe('los grupos en lon/lat, para el mapa', () => {
  it('los mismos grupos que en el visor, con las coordenadas del contrato en lon/lat', () => {
    const mapped = georeferenced(analysis)
    const groups = levelGroups(mapped, all, false, 'lonlat')
    expect(groups.map((g) => g.id)).toEqual(levelGroups(mapped, all, false).map((g) => g.id))
    const high = groups.find((g) => g.id === 'active_fire-test-high')!
    expect(high.zones[0]?.polygon).toEqual([[[-4, 40], [-3.999, 40], [-3.999, 39.999], [-4, 40]]])
  })

  it('sin contornos en lon/lat (sin georreferencia) no hay nada que dibujar en el mapa', () => {
    expect(levelGroups(analysis, all, false, 'lonlat')).toEqual([])
  })
})

describe('las zonas del área quemada bajo un punto, para el tooltip del visor', () => {
  // Lo probable, a la izquierda, con un hueco; lo posible, partido en dos zonas por sus motivos; un trozo suelto.
  const burned = makeAnalysis([
    layerOf('burned_area', [
      zone('high', [], square([0, 0, 10, 10]), square([4, 4, 6, 6])),
      zone('nominal', [], square([10, 0, 20, 10])),
      zone('nominal', ['gap_filled'], square([20, 0, 30, 10])),
      zone('low', ['growth_only'], square([40, 0, 42, 2])),
    ]),
  ])
  const at = (x: number, y: number, hideLow = false) =>
    burnedZonesAt(burned, [x, y], hideLow).map((z: Zone) => `${z.level} ${z.reasons.join(',')}`.trim())

  it('la zona que tiene dentro el punto, con su nivel y sus motivos', () => {
    expect(at(2, 2)).toEqual(['high'])
    expect(at(15, 5)).toEqual(['nominal'])
    expect(at(25, 5)).toEqual(['nominal gap_filled'])
    expect(at(41, 1)).toEqual(['low growth_only'])
  })

  it('ninguna fuera de las zonas ni en sus huecos', () => {
    expect(at(5, 5)).toEqual([])
    expect(at(35, 5)).toEqual([])
    expect(at(5, 12)).toEqual([])
  })

  it('al ocultar el nivel bajo, los trozos sueltos no salen', () => {
    expect(at(41, 1, true)).toEqual([])
  })

  it('sin área quemada, ninguna', () => {
    expect(burnedZonesAt(makeAnalysis([]), [2, 2], false)).toEqual([])
  })
})

describe('la intensidad de la trama del humo en el visor', () => {
  it('atenúa el relleno del humo y no el del fuego: el visor dibuja los dos como el mapa', () => {
    const both = makeAnalysis([makeLayer('active_fire', ['high']), makeLayer('smoke', ['nominal'])])
    const groups = levelGroups(both, new Set(['active_fire-test', 'smoke-test']), false)
    const alpha = (strength: number, id: string) => {
      const layer = fireAndSmokeLayers(groups, { levels: true, opacity: 1, smokeStrength: strength }).find(
        (l) => l.id === id,
      )
      return (layer?.props as unknown as { getFillColor: number[] }).getFillColor[3]!
    }
    expect(alpha(0.5, 'smoke-test-nominal')).toBeLessThan(alpha(1, 'smoke-test-nominal'))
    expect(alpha(0.5, 'active_fire-test-high')).toBe(alpha(1, 'active_fire-test-high'))
  })
})
