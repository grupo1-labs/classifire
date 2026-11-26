import { describe, expect, it } from 'vitest'

import type { Analysis, Extra, FirePerimeter, Layer, Measure, NearbySettlement } from '@/api/types'
import type { AffectedRoad } from '@/capas'
import { makeAnalysis, makeLayer } from '@/viewer/fixtures'

import { communique } from './communique'

const ha = (value: number, range: [number, number] | null = null, bound: Measure['bound'] = null): Measure => ({
  value,
  unit: 'ha',
  range,
  bound,
})

/** El área quemada con su área y, si se da, su perímetro del incendio. */
function burned(area: Measure, firePerimeter: FirePerimeter | null = null): Layer {
  return {
    ...makeLayer('burned_area', ['high', 'nominal']),
    measures: {
      area,
      // El de la capa: con «≥», nunca va en el comunicado.
      perimeter: { value: 1_977_000, unit: 'm', range: null, bound: 'lower' },
      by_level: [],
      component_count: 1600,
      components: [],
    },
    fire_perimeter: firePerimeter,
  }
}

/** Ávila-Madrid situada en el mapa, el 26 jul a las 11:15 UTC (la de paso de Sentinel-2). */
function located(layers: Layer[], extras: Extra[] = []): Analysis {
  return {
    ...makeAnalysis(layers, extras),
    scale_m: 12.35,
    acquisition_date: {
      value: '2026-07-26',
      source: 'declared',
      time: { utc: '11:15:00', source: 'approximate' },
    },
  }
}

const AREA = ha(32_877, [30_214, 35_712])

const PERIMETER: FirePerimeter = {
  pixel: { type: 'MultiPolygon', coordinates: [] },
  lonlat: null,
  length: { value: 638_412, unit: 'm', range: [631_000, 645_900], bound: null },
  parts: 12,
  outside: ha(310, [290, 330]),
  method: 'prueba',
}

function settlement(name: string, lonlat: [number, number], inBurned: boolean): NearbySettlement {
  return {
    name,
    lonlat,
    distance: { value: 3000, unit: 'm', range: [2980, 3020], bound: null },
    bearing_deg: 90,
    front_lonlat: [-4.3, 40.3],
    population: 1000,
    population_year: 2024,
    in_burned_area: inBurned,
  }
}

const CLOSING = 'Análisis automático de la imagen: verificar antes de difundir.'

describe('la frase del comunicado, con escala', () => {
  it('da las hectáreas redondeadas con su horquilla, la fecha y la hora de la imagen', () => {
    const { text, note } = communique(located([burned(AREA)]))
    expect(text).toBe(
      'Según la imagen Sentinel-2 del 26 de julio de 2026, hacia las 13:15 hora peninsular, el incendio ha ' +
        `afectado a unas 32.900 ha (entre 30.200 y 35.700). ${CLOSING}`,
    )
    expect(note).toBeNull()
  })

  it('sin perímetro del incendio no lo nombra, ni da el perímetro de la capa', () => {
    const { text } = communique(located([burned(AREA)]))
    expect(text).not.toContain('Perímetro')
    expect(text).not.toContain('1.977')
    expect(text).not.toContain('≥')
  })

  it('con perímetro del incendio, da sus km y sus partes', () => {
    const { text } = communique(located([burned(AREA, PERIMETER)]))
    expect(text).toContain('(entre 30.200 y 35.700). Perímetro del incendio: unos 638 km, en 12 partes. ')
  })

  it('un perímetro de una parte no dice partes, y uno corto va con un decimal', () => {
    const short = {
      ...PERIMETER,
      length: { ...PERIMETER.length, value: 4_560 },
      parts: 1,
    }
    expect(communique(located([burned(AREA, short)])).text).toContain('Perímetro del incendio: unos 4,6 km. ')
  })

  it('con la hora de los metadatos dice «a las», y sin hora no la inventa', () => {
    const known = located([burned(AREA)])
    known.acquisition_date = {
      value: '2026-07-26',
      source: 'file',
      time: { utc: '11:07:31', source: 'file' },
    }
    expect(communique(known).text).toMatch(/^Según la imagen Sentinel-2 del 26 de julio de 2026, a las 13:08 hora/)

    known.acquisition_date = {
      value: '2026-07-26',
      source: 'declared',
      time: null,
    }
    expect(communique(known).text).toMatch(/^Según la imagen Sentinel-2 del 26 de julio de 2026, el incendio/)

    known.acquisition_date = null
    expect(communique(known).text).toMatch(/^Según la imagen Sentinel-2, de fecha desconocida, el incendio/)
  })

  it('redondea a tres cifras sin bajar de la hectárea, y una cota es «al menos»', () => {
    expect(communique(located([burned(ha(958.16, [368.45, 1847.42]))])).text).toContain(
      'a unas 958 ha (entre 368 y 1.850).',
    )
    expect(communique(located([burned(ha(8.84, [3.32, 15.24]))])).text).toContain('a unas 9 ha (entre 3 y 15).')
    expect(communique(located([burned(ha(14_308.7, null, 'lower'))])).text).toContain(
      'ha afectado al menos a 14.300 ha.',
    )
  })

  it('sin nada quemado, lo dice', () => {
    expect(communique(located([burned(ha(0, [0, 0]))])).text).toContain(
      'de julio de 2026, hacia las 13:15 hora peninsular, no se detecta área quemada. ',
    )
  })

  it('nombra los núcleos dentro del área quemada y los que están a 1 km o menos de ella', () => {
    const layer = burned(AREA)
    // Un cuadrado quemado de ~1,7 km de lado en lon/lat.
    const square: [number, number][] = [
      [-4.4, 40.4],
      [-4.38, 40.4],
      [-4.38, 40.385],
      [-4.4, 40.385],
      [-4.4, 40.4],
    ]
    layer.contours = {
      pixel: layer.contours!.pixel,
      lonlat: {
        type: 'FeatureCollection',
        features: [
          {
            type: 'Feature',
            geometry: { type: 'MultiPolygon', coordinates: [[square]] },
            properties: { level: 'nominal', reasons: [] },
          },
        ],
      },
    }
    const analysis = located([layer])
    analysis.nearby = {
      radius_m: 10_000,
      attribution: 'IGN',
      settlements: [
        settlement('Lejos', [-4.3, 40.39], false), // a ~6,8 km del borde
        settlement('Junto', [-4.37, 40.39], false), // a ~850 m del borde este
        settlement('Dentro', [-4.39, 40.39], true),
        settlement('Otro dentro', [-4.395, 40.392], true),
      ],
    }
    expect(communique(analysis).text).toContain(
      ' Núcleos dentro del área quemada o junto a ella: Dentro, Otro dentro y Junto. ',
    )
  })

  it('con muchos núcleos, nombra ocho y cuenta el resto', () => {
    const analysis = located([burned(AREA)])
    const names = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J']
    analysis.nearby = {
      radius_m: 10_000,
      attribution: 'IGN',
      settlements: names.map((n) => settlement(n, [-4.39, 40.39], true)),
    }
    expect(communique(analysis).text).toContain('junto a ella: A, B, C, D, E, F, G, H y 2 más. ')
  })

  it('sin ningún núcleo junto al área quemada, no los nombra', () => {
    const analysis = located([burned(AREA)])
    analysis.nearby = {
      radius_m: 10_000,
      attribution: 'IGN',
      settlements: [settlement('Lejos', [-4.3, 40.3], false)],
    }
    expect(communique(analysis).text).not.toContain('Núcleos')
  })
})

describe('las carreteras afectadas en el comunicado', () => {
  const road = (ref: string | null) => ({ ref, name: ref ? null : 'Carretera de Ávila' }) as AffectedRoad

  it('nombra por su código las seis primeras y cuenta el resto; las que no tienen código, no', () => {
    const roads = ['M-957', 'M-510', 'M-501', null, 'CL-501', 'N-403', 'M-507', 'AV-902'].map(road)
    const { text } = communique(located([burned(AREA)]), roads)
    expect(text).toContain(
      '(entre 30.200 y 35.700). Carreteras afectadas: M-957, M-510, M-501, CL-501, N-403, M-507 y 1 más. ',
    )
  })

  it('con pocas, las nombra todas; sin carreteras con código, no las nombra', () => {
    expect(communique(located([burned(AREA)]), [road('M-501'), road('N-403')]).text).toContain(
      'Carreteras afectadas: M-501 y N-403. ',
    )
    expect(communique(located([burned(AREA)]), [road(null)]).text).not.toContain('Carreteras')
  })
})

describe('sin escala', () => {
  function inPixels(extras: Extra[] = []): Analysis {
    const analysis = located(
      [
        burned({
          value: 215_000,
          unit: 'px2',
          range: [198_000, 233_000],
          bound: null,
        }),
      ],
      extras,
    )
    analysis.scale_m = null
    return analysis
  }
  const registration = (status: Extra['status'], reason: string | null = null): Extra => ({
    name: 'registration',
    status,
    reason,
  })

  it('no da píxeles ni frase que copiar', () => {
    const { text, note } = communique(inPixels())
    expect(text).toBeNull()
    expect(note).not.toMatch(/px|215/)
    expect(note).toBe(
      'Sin escala, la imagen no da hectáreas. Llegan al situar la imagen en el mapa o al dar los metros por píxel.',
    )
  })

  it('mientras se sitúa en el mapa, lo dice', () => {
    expect(communique(inPixels([registration('pending')])).note).toBe(
      'Situando la imagen en el mapa: las hectáreas llegan en cuanto termine.',
    )
  })

  it('si no se ha podido situar, dice por qué', () => {
    const reason = 'necesita permiso para usar la biblioteca de referencia (datos externos)'
    expect(communique(inPixels([registration('not_applicable', reason)])).note).toBe(
      `Sin escala, la imagen no da hectáreas. Llegan al situar la imagen en el mapa, y no se ha podido: ${reason}. ` +
        'También al dar los metros por píxel.',
    )
  })
})

describe('sin incendio', () => {
  /** El área quemada con todo en nivel bajo: lo que deja el análisis de una imagen sin incendio. */
  const lowOnly = (area: Measure): Layer => ({ ...burned(area), contours: makeLayer('burned_area', ['low']).contours })
  const NO_FIRE = 'Según la imagen Sentinel-2 del 26 de julio de 2026, hacia las 13:15 hora peninsular, no se detecta ningún incendio.'

  it('con todo en nivel bajo, no habla de un incendio ni da cifras', () => {
    const analysis = located([lowOnly(ha(102, [80, 130])), makeLayer('active_fire', ['low'])])
    expect(communique(analysis)).toEqual({ text: null, note: NO_FIRE })
  })

  it('sin escala, lo dice igual: no hacen falta hectáreas', () => {
    const analysis = { ...located([lowOnly({ value: 1820, unit: 'px2', range: null, bound: null })]), scale_m: null }
    expect(communique(analysis)).toEqual({ text: null, note: NO_FIRE })
  })

  it('con el fuego activo por encima del nivel bajo, sí es un incendio', () => {
    const analysis = located([lowOnly(ha(102, [80, 130])), makeLayer('active_fire', ['nominal'])])
    expect(communique(analysis).text).toContain('el incendio ha afectado a unas 102 ha (entre 80 y 130)')
  })
})

it('sin área quemada medida, no hay frase y dice por qué', () => {
  const { text, note } = communique(located([makeLayer('burned_area', [], false)]))
  expect(text).toBeNull()
  expect(note).toBe('Sin área quemada: Falta la banda B12 en la escena.')
})
