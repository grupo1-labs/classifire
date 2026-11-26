import { describe, expect, it } from 'vitest'

import type { Analysis, Layer, NearbySettlement } from '@/api/types'
import { makeAnalysis, makeLayer } from '@/viewer/fixtures'

import { underSmoke } from './underSmoke'

/** Un núcleo cercano en `lonlat`, a 1 km del frente activo. */
function settlement(name: string, lonlat: [number, number]): NearbySettlement {
  return {
    name,
    lonlat,
    distance: { value: 1000, unit: 'm', range: [990, 1010], bound: null },
    bearing_deg: 90,
    front_lonlat: lonlat,
    population: 100,
    population_year: 2024,
    in_burned_area: false,
  }
}

/** Un humo en lon/lat: un cuadrado de 0 a 10° con un hueco de 4 a 6°, y otro trozo de 20 a 22°. */
function smoke(): Layer {
  const ring = (x0: number, x1: number): [number, number][] => [
    [x0, x0],
    [x1, x0],
    [x1, x1],
    [x0, x1],
    [x0, x0],
  ]
  return {
    ...makeLayer('smoke', ['nominal']),
    contours: {
      pixel: { type: 'FeatureCollection', features: [] },
      lonlat: {
        type: 'FeatureCollection',
        features: [
          {
            type: 'Feature',
            geometry: { type: 'MultiPolygon', coordinates: [[ring(0, 10), ring(4, 6)], [ring(20, 22)]] },
            properties: { level: 'nominal', reasons: [] },
          },
        ],
      },
    },
  }
}

function analysis(layers: Layer[], settlements: NearbySettlement[]): Analysis {
  return { ...makeAnalysis(layers), nearby: { radius_m: 10_000, attribution: 'IGN', settlements } }
}

describe('qué núcleos quedan bajo el humo de la imagen', () => {
  it('los que tienen su punto dentro del humo, no en sus huecos ni fuera', () => {
    const settlements = [
      settlement('dentro', [2, 3]),
      settlement('en el hueco', [5, 5]),
      settlement('fuera', [15, 15]),
      settlement('en el otro trozo', [21, 21.5]),
    ]
    expect(underSmoke(analysis([smoke()], settlements))).toEqual([true, false, false, true])
  })

  it('sin humo, sin humo situado o sin núcleos, ninguno', () => {
    const settlements = [settlement('a', [2, 3])]
    expect(underSmoke(analysis([], settlements))).toEqual([false])
    expect(underSmoke(analysis([makeLayer('smoke', ['nominal'])], settlements))).toEqual([false])
    expect(underSmoke(makeAnalysis([smoke()]))).toEqual([])
  })
})
