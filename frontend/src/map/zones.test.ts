import { describe, expect, it } from 'vitest'

import type { Analysis, LayerMeasures, NearbySettlement } from '@/api/types'
import { makeAnalysis, makeLayer } from '@/viewer/fixtures'

import { fireZones } from './zones'

// Una imagen de 2000 × 2000 px con los ejes de lon/lat: 0,0001° por píxel, que en x son ~8,5 m y en y ~11,1 m.
const LON0 = -4.5
const LAT0 = 40.5
const DEG_PER_PX = 1e-4
const PX_X_M = 111_320 * DEG_PER_PX * Math.cos((40.4 * Math.PI) / 180)

type Box = [x0: number, y0: number, x1: number, y1: number]
/** Un trozo: sus hectáreas y su caja en px. */
type Piece = [ha: number, box: Box]
/** Trozos de 100 ha en estas cajas. */
const of100 = (...boxes: Box[]): Piece[] => boxes.map((box) => [100, box])
/** Un trozo de `ha` hectáreas en la caja `box` (px), con su centro en el medio y una horquilla de ±20 %. */
function piece(ha: number, [x0, y0, x1, y1]: Box): LayerMeasures['components'][number] {
  const [cx, cy] = [(x0 + x1) / 2, (y0 + y1) / 2]
  return {
    area: { value: ha, unit: 'ha', range: [ha * 0.8, ha * 1.2], bound: null },
    centroid_px: [cx, cy],
    centroid_lonlat: [LON0 + cx * DEG_PER_PX, LAT0 - cy * DEG_PER_PX],
    bbox_px: [x0, y0, x1, y1],
  }
}

/** Un análisis situado en el mapa con estos trozos de área quemada y de fuego activo. */
function located(burned: Piece[], fire: Piece[] = []): Analysis {
  const layer = (kind: 'burned_area' | 'active_fire', list: Piece[]) => {
    const pieces = list.map(([ha, box]) => piece(ha, box))
    const area = pieces.reduce((sum, p) => sum + p.area.value, 0)
    return {
      ...makeLayer(kind, ['nominal']),
      measures: {
        area: { value: area, unit: 'ha' as const, range: null, bound: null },
        perimeter: { value: 0, unit: 'm' as const, range: null, bound: 'lower' as const },
        by_level: [],
        component_count: pieces.length,
        components: pieces,
      },
    }
  }
  const W = LON0 + 2000 * DEG_PER_PX
  const S = LAT0 - 2000 * DEG_PER_PX
  return {
    ...makeAnalysis([layer('burned_area', burned), layer('active_fire', fire)]),
    grid: { width: 2000, height: 2000 },
    georeference: {
      source: 'file',
      crs: 'EPSG:4326',
      transform: [DEG_PER_PX, 0, LON0, 0, -DEG_PER_PX, LAT0],
      corners_lonlat: [
        [LON0, LAT0],
        [W, LAT0],
        [W, S],
        [LON0, S],
      ],
      residual_m: null,
      inliers: null,
      reference_scene: null,
    },
  }
}

/** Un núcleo cercano a `meters` m de su punto más próximo del frente, en el píxel `front`. */
function settlement(
  name: string,
  population: number | null,
  [x, y]: [number, number],
  meters = 1000,
): NearbySettlement {
  const front: [number, number] = [LON0 + x * DEG_PER_PX, LAT0 - y * DEG_PER_PX]
  return {
    name,
    lonlat: [front[0] + 0.01, front[1]],
    distance: { value: meters, unit: 'm', range: null, bound: null },
    bearing_deg: 90,
    front_lonlat: front,
    population,
    population_year: 2024,
    in_burned_area: false,
  }
}

describe('cómo se agrupan y se nombran las zonas', () => {
  /** Dos trozos de 100 px de lado en la misma fila, con `gapM` metros entre sus cajas. */
  const apart = (gapM: number): Piece[] => {
    const gap = Math.round(gapM / PX_X_M)
    return of100([100, 500, 200, 600], [200 + gap, 500, 300 + gap, 600])
  }

  it('sin georreferencia no hay zonas', () => {
    expect(fireZones({ ...located(apart(5000)), georeference: null })).toEqual([])
  })

  it('sin incendio, con todo de nivel bajo, no hay zonas', () => {
    const analysis = located(apart(1000), of100([150, 520, 160, 530]))
    expect(fireZones(analysis)).toHaveLength(1)
    const layers = analysis.layers.map((l) => ({ ...l, contours: makeLayer(l.kind, ['low']).contours }))
    expect(fireZones({ ...analysis, layers })).toEqual([])
  })

  it('dos trozos a 1 km son una sola zona, «Principal»; a 2 km, dos: Oeste y Este', () => {
    expect(fireZones(located(apart(1000))).map((z) => z.name)).toEqual(['Principal'])
    expect(fireZones(located(apart(2000))).map((z) => z.name)).toEqual(['Oeste', 'Este'])
  })

  it('más separadas de norte a sur que de este a oeste: Norte y Sur, en ese orden', () => {
    const zones = fireZones(located(of100([300, 1500, 400, 1600], [100, 100, 200, 200])))
    expect(zones.map((z) => z.name)).toEqual(['Norte', 'Sur'])
    expect(zones[0]!.center[1]).toBeGreaterThan(zones[1]!.center[1])
  })

  it('un trozo suelto con menos del 10 % del área de la mayor no es una zona, y como mucho hay dos', () => {
    const [big, mid, small]: Box[] = [
      [100, 100, 200, 200],
      [800, 100, 900, 200],
      [1500, 100, 1600, 200],
    ]
    const names = (areas: number[]) =>
      fireZones(located(areas.map((ha, i): Piece => [ha, [big, mid, small][i]!]))).map((z) => [z.name, z.burned?.value])
    expect(names([1000, 50])).toEqual([['Principal', 1000]])
    expect(names([1000, 500, 200])).toEqual([
      ['Oeste', 1000],
      ['Este', 500],
    ])
  })

  it('suma el área quemada y el fuego activo de sus trozos, con sus horquillas', () => {
    const [west] = fireZones(
      located(
        [
          [1000, [100, 100, 300, 300]],
          [200, [310, 100, 400, 200]],
        ],
        [[30, [250, 150, 280, 180]]],
      ),
    )
    expect(west!.burned).toEqual({ value: 1200, unit: 'ha', range: [960, 1440], bound: null })
    expect(west!.fire).toEqual({ value: 30, unit: 'ha', range: [24, 36], bound: null })
    expect(fireZones(located(of100([100, 100, 200, 200])))[0]!.fire).toBeNull()
  })

  it('la nombra el núcleo más cercano a su frente con 1.000 habitantes o más; si no hay, el más cercano', () => {
    const analysis: Analysis = {
      ...located(apart(5000)),
      external_sources: ['settlements'],
      nearby: {
        radius_m: 10_000,
        attribution: 'IGN',
        // Del más próximo al más lejano, como en el contrato.
        settlements: [
          settlement('Caserío', 5, [150, 550], 900),
          settlement('Sin censo', null, [850, 550], 1000),
          settlement('Villa', 4130, [150, 550], 1800),
          settlement('Aldea', 300, [850, 550], 2500),
          settlement('Ciudad', 9000, [150, 550], 4000),
        ],
      },
    }
    expect(fireZones(analysis).map((z) => [z.name, z.namedAfter, z.nearbyCount])).toEqual([
      ['Oeste', 'Villa', 3],
      ['Este', 'Sin censo', 2],
    ])
  })

  it('un núcleo cuyo punto del frente cae en un trozo suelto, que no es zona, no cuenta en ninguna', () => {
    const analysis: Analysis = {
      ...located([...apart(5000), [5, [1500, 1500, 1510, 1510]]]),
      external_sources: ['settlements'],
      nearby: {
        radius_m: 10_000,
        attribution: 'IGN',
        settlements: [settlement('Junto al suelto', 2000, [1505, 1505]), settlement('Villa', 4130, [150, 550])],
      },
    }
    expect(fireZones(analysis).map((z) => [z.name, z.namedAfter, z.nearbyCount])).toEqual([
      ['Oeste', 'Villa', 1],
      ['Este', null, 0],
    ])
  })

  it('el núcleo de 1.000 habitantes o más solo la nombra a 5 km o menos de su frente; si no, el más cercano', () => {
    const analysis: Analysis = {
      ...located(apart(5000)),
      external_sources: ['settlements'],
      nearby: {
        radius_m: 10_000,
        attribution: 'IGN',
        settlements: [settlement('Aldea', 900, [150, 550], 500), settlement('Ciudad', 1200, [150, 550], 9800)],
      },
    }
    expect(fireZones(analysis)[0]!.namedAfter).toBe('Aldea')
  })

  it('su centro es el de su área quemada: el fuego activo, que está dentro, no pesa dos veces', () => {
    const [zone] = fireZones(located([[1000, [100, 100, 300, 300]]], [[500, [250, 250, 300, 300]]]))
    expect(zone!.center[0]).toBeCloseTo(LON0 + 200 * DEG_PER_PX, 9)
    expect(zone!.center[1]).toBeCloseTo(LAT0 - 200 * DEG_PER_PX, 9)
  })

  it('si al análisis le faltan trozos que suman más del 1 % de la capa, las cifras son un mínimo', () => {
    const missing = (ha: number) => {
      const analysis = located(apart(5000))
      const burned = analysis.layers[0]!.measures!
      burned.area.value += ha
      burned.component_count += 40
      return fireZones(analysis).map((z) => z.burned!.bound)
    }
    expect(missing(1)).toEqual([null, null])
    expect(missing(30)).toEqual(['lower', 'lower'])
  })

  it('sin núcleos cercanos en el análisis, ni núcleo que la nombre ni cuenta', () => {
    expect(fireZones(located(apart(5000))).map((z) => [z.namedAfter, z.nearbyCount])).toEqual([
      [null, null],
      [null, null],
    ])
  })
})
