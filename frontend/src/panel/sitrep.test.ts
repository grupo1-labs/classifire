import { describe, expect, it } from 'vitest'

import type { Analysis, Layer, Measure, NearbySettlement } from '@/api/types'
import type { AffectedRoad } from '@/capas'
import { makeAnalysis, makeLayer } from '@/viewer/fixtures'

import { sitrep } from './sitrep'

const measure = (value: number, range: [number, number]): Measure => ({ value, unit: 'ha', range, bound: null })

function layer(kind: Layer['kind'], area: Measure, extra: Partial<Layer> = {}): Layer {
  return {
    ...makeLayer(kind, ['nominal']),
    measures: { area, perimeter: area, by_level: [], component_count: 1, components: [] },
    ...extra,
  }
}

function settlement(name: string, meters: number, population: number | null, inside = false): NearbySettlement {
  return {
    name,
    lonlat: [-4.6, 40.3],
    distance: { value: meters, unit: 'm', range: [meters - 10, meters + 10], bound: null },
    bearing_deg: 282,
    front_lonlat: [-4.6, 40.3],
    population,
    population_year: 2024,
    in_burned_area: inside,
  }
}

/** Ávila-Madrid, con sus cifras redondeadas y sus tres primeros núcleos. */
const AVILA: Analysis = {
  ...makeAnalysis([
    layer('burned_area', measure(31_525.3, [29_166.8, 33_976.9]), {
      fire_perimeter: {
        length: { value: 648_740, unit: 'm', range: [638_393, 648_740], bound: null },
        parts: 5,
        outside: null,
        method: 'prueba',
        pixel: null,
        lonlat: null,
      } as unknown as Layer['fire_perimeter'],
    }),
    layer('active_fire', measure(184.7, [108.4, 276.3])),
    layer('smoke', measure(106_652.8, [105_297, 107_945])),
  ]),
  id: '9448ec25bd7f3633',
  scale_m: 12.35,
  acquisition_date: { value: '2026-07-26', source: 'declared', time: { utc: '11:15:00', source: 'approximate' } },
  smoke_direction: { toward_deg: 160.2, uncertainty_deg: 74.3, reference: 'image', plumes: [] },
  georeference: {
    source: 'registration',
    crs: 'EPSG:4326',
    transform: [1, 0, 0, 0, -1, 0],
    corners_lonlat: [
      [-4.94, 40.81],
      [-3.49, 40.81],
      [-3.49, 40.13],
      [-4.94, 40.13],
    ],
    residual_m: 10.92,
    inliers: 1456,
    reference_scene: 'Sierra Oeste 16 jul',
  },
  nearby: {
    radius_m: 10_000,
    attribution: 'IGN · INE',
    settlements: [
      settlement('Piedralaves', 878, 2118),
      settlement('Costa de Madrid', 908, 245),
      settlement('La Rinconada', 1600, 23, true),
      settlement('Navas del Rey', 6000, 2900),
    ],
  },
}

const lines = (text: string) => text.split('\n')

describe('el parte de situación, en formato de mensaje (SITREP)', () => {
  const text = sitrep(AVILA, {
    title: 'Incendio Ávila-Madrid',
    province: null,
    smoke: [true, false, false, false],
    now: new Date('2026-10-16T02:20:00Z'),
  })

  it('abre con la imagen y la emisión en grupo fecha-hora, y el lugar', () => {
    expect(lines(text).slice(0, 4)).toEqual([
      'PARTE DE SITUACIÓN · SITREP',
      'IMAGEN    261115Z JUL 26 (13:15 h. pen. aprox.)',
      'EMISIÓN   160220Z OCT 26',
      'LUGAR     INCENDIO ÁVILA-MADRID',
    ])
  })

  it('da la situación con sus horquillas, redondeadas como en un comunicado', () => {
    expect(text).toContain('   Área quemada   ≈ 31.500 ha (29.200–34.000)')
    expect(text).toContain('   Perímetro      649 km · 5 partes')
    expect(text).toContain('   Fuego activo   185 ha (108–276)')
    expect(text).toContain('   Humo           107.000 ha (105.000–108.000) · hacia SSE')
  })

  it('dice cuánto se fía: el registro y el humo', () => {
    expect(text).toContain('   Registro: residuo 11 m, 1.456 puntos')
    expect(text).toContain('   El humo puede ocultar área quemada.')
  })

  it('nombra los núcleos de dentro, los cercanos con distancia y rumbo, y los que quedan bajo el humo', () => {
    expect(text).toContain('   Dentro: La Rinconada')
    expect(text).toMatch(/ {3}Piedralaves +880 m O +2\.118 hab/)
    // A más de 2 km, solo cuenta en el total.
    expect(text).not.toContain('Navas del Rey')
    expect(text).toContain('   4 a ≤ 10 km · ≈ 5.286 hab')
    expect(text).toContain('   Bajo el humo: 1 · ≈ 2.118 hab')
  })

  it('acaba diciendo que informa y no recomienda medios, y que es un borrador', () => {
    expect(lines(text).slice(-2)).toEqual([
      'INFORMA; NO RECOMIENDA MEDIOS.',
      'ANÁLISIS AUTOMÁTICO: VERIFICAR ANTES DE DIFUNDIR.',
    ])
  })
})

/** Una carretera afectada de `capas/carreteras.json`, con lo que el parte lee de ella. */
const road = (ref: string | null, name: string | null, fireM: number | null): AffectedRoad => ({
  ref,
  name,
  road_class: 'primary',
  states: fireM !== null && fireM <= 500 ? ['near_active_fire', 'crosses_fire_perimeter'] : ['crosses_fire_perimeter'],
  crossings: 2,
  crossings_lonlat: [],
  burned_length_m: 800,
  active_fire_distance_m: fireM,
  label_lonlat: [-4.4, 40.4],
  geometry: { type: 'MultiLineString', coordinates: [] },
  course: { type: 'MultiLineString', coordinates: [] },
  cut: { type: 'MultiLineString', coordinates: [] },
  at_risk: { type: 'MultiLineString', coordinates: [] },
})

describe('las carreteras afectadas en el parte', () => {
  // Las seis primeras de Ávila-Madrid, como las ordena el precálculo: primero las que pasan junto al fuego activo.
  const roads = [
    road('M-957', 'Carretera de la Virgen de la Nueva', 42),
    road('M-510', 'Carretera de Collado Villalba a Aldea del Fresno', 140),
    road('M-501', 'Autovía de los Pantanos', 192),
    road('CL-501', null, 283),
    road('N-403', 'Carretera Toledo a Valladolid', 1255),
    road(null, 'Carretera de Ávila', 2674),
    road('M-507', 'Avenida Juan Carlos I', 3000),
  ]
  const context = { title: 'Incendio Ávila-Madrid', province: null, smoke: [], now: new Date('2026-10-16T02:20:00Z') }

  it('las seis primeras, con la distancia al fuego activo de las que pasan junto a él, en líneas de 46', () => {
    const text = sitrep(AVILA, { ...context, roads })
    const at = lines(text).indexOf('4. CARRETERAS AFECTADAS (7)')
    expect(lines(text).slice(at, at + 5)).toEqual([
      '4. CARRETERAS AFECTADAS (7)',
      '   M-957 (40 m) · M-510 (140 m) · M-501 (190 m)',
      '   CL-501 (280 m) · N-403 · Carretera de Ávila …',
      '',
      '5. FUENTES',
    ])
    expect(text).toContain('   IGN · INE · OSM · análisis 9448ec25')
  })

  it('sin las capas de las carreteras, el parte no tiene esa sección', () => {
    expect(sitrep(AVILA, context)).not.toContain('CARRETERAS')
  })
})

describe('el parte de una imagen sin incendio', () => {
  it('con todo en nivel bajo, no da hectáreas: dice que no se detecta', () => {
    const low = { ...layer('burned_area', measure(102, [80, 130])), contours: makeLayer('burned_area', ['low']).contours }
    const text = sitrep(makeAnalysis([low]), { title: 'Sin incendio detectado', province: null, smoke: [], now: new Date() })
    expect(text).toContain('   Incendio       no se detecta (lo marcado es de nivel bajo)')
    expect(text).not.toContain(' ha ')
  })
})

describe('el parte sin situar en el mapa', () => {
  it('no da coordenadas ni núcleos, y dice por qué no hay hectáreas', () => {
    const unsituated: Analysis = {
      ...makeAnalysis([layer('burned_area', { value: 9000, unit: 'px2', range: [8000, 10_000], bound: null })]),
      extras: [{ name: 'registration', status: 'not_applicable', reason: 'no se reconoce la zona', seconds: null }],
    }
    const text = sitrep(unsituated, { title: 'Incendio', province: null, smoke: [], now: new Date() })
    expect(text).not.toContain('MGRS')
    expect(text).toContain('   Área quemada   sin escala: las hectáreas llegan al situar la imagen')
    expect(text).toContain('   Sin situar en el mapa: no se reconoce la zona.')
  })
})
