// @vitest-environment jsdom
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'

import type { Analysis, FirePerimeter, Layer, Measure } from '@/api/types'
import { makeAnalysis, makeLayer } from '@/viewer/fixtures'

import { Situation } from './Situation'

const ha = (value: number, range: [number, number] | null = null, bound: Measure['bound'] = null): Measure => ({
  value,
  unit: 'ha',
  range,
  bound,
})

function layer(kind: Layer['kind'], area: Measure, levels: ('high' | 'nominal' | 'low')[] = ['high']): Layer {
  return {
    ...makeLayer(kind, levels),
    measures: {
      area,
      // El de la capa: con «≥», nunca va en la Situación.
      perimeter: { value: 1_977_000, unit: 'm', range: null, bound: 'lower' },
      by_level: [],
      component_count: 1,
      components: [],
    },
  }
}

const PERIMETER: FirePerimeter = {
  pixel: { type: 'MultiPolygon', coordinates: [] },
  lonlat: null,
  length: { value: 638_412, unit: 'm', range: [631_000, 645_900], bound: null },
  parts: 12,
  outside: ha(310, [290, 330]),
  method: 'prueba',
}

function analysis(layers: Layer[]): Analysis {
  return {
    ...makeAnalysis(layers),
    scale_m: 12.35,
    acquisition_date: { value: '2026-07-26', source: 'declared', time: { utc: '11:15:00', source: 'approximate' } },
  }
}

/** Lo que dice cada cifra: su nombre, su valor y su línea pequeña. */
function tiles(html: string): string[] {
  const page = new DOMParser().parseFromString(html, 'text/html')
  return [...page.querySelectorAll('.tile')].map((t) => (t.textContent ?? '').replace(/\s+/g, ' ').trim())
}

describe('la Situación de la columna', () => {
  it('el área quemada redondeada con su horquilla, y el perímetro del incendio con sus partes, no el de la capa', () => {
    const burned = { ...layer('burned_area', ha(32_877, [30_214, 35_712])), fire_perimeter: PERIMETER }
    const html = renderToStaticMarkup(<Situation analysis={analysis([burned])} underSmoke={[]} />)
    expect(tiles(html)).toEqual(['Área quemada≈ 32.900ha30.200–35.700 ha', 'Perímetro638km12 partes'])
    expect(html).toContain('26.07.2026 · 13:15')
  })

  it('sin perímetro del incendio, no da perímetro: nunca el de la capa', () => {
    const html = renderToStaticMarkup(<Situation analysis={analysis([layer('burned_area', ha(900, [800, 1000]))])} underSmoke={[]} />)
    expect(tiles(html).map((t) => t.split(/[≈≥\d]/)[0])).toEqual(['Área quemada'])
  })

  it('una cota es «≥», y un perímetro corto va con un decimal y en una parte', () => {
    const short: FirePerimeter = { ...PERIMETER, length: { value: 8_420, unit: 'm', range: [8_310, 8_530], bound: null }, parts: 1 }
    const burned = { ...layer('burned_area', ha(958.2, null, 'lower')), fire_perimeter: short }
    expect(tiles(renderToStaticMarkup(<Situation analysis={analysis([burned])} underSmoke={[]} />))).toEqual([
      'Área quemada≥ 958ha',
      'Perímetro8,4km1 parte',
    ])
  })

  it('el humo con su horquilla y, si cubre núcleos, cuántos y su población', () => {
    const smoke = layer('smoke', ha(106_652, [105_297, 107_944]), ['nominal'])
    const base = analysis([layer('burned_area', ha(900, [800, 1000])), smoke])
    expect(tiles(renderToStaticMarkup(<Situation analysis={base} underSmoke={[]} />))[1]).toBe(
      'Humo107.000ha105.000–108.000 ha · puede ocultar área quemada',
    )
    const settlement = { ...makeAnalysisSettlement(), population: 2118 }
    const covered = { ...base, nearby: { radius_m: 10_000, attribution: 'IGN', settlements: [settlement] } }
    expect(tiles(renderToStaticMarkup(<Situation analysis={covered} underSmoke={[true]} />))[1]).toBe(
      'Humo107.000hacubre 1 núcleo · ≈ 2.118 hab',
    )
  })

  it('sin escala, o sin nada por encima del nivel bajo, no hay cifras: la frase dice por qué', () => {
    const px = layer('burned_area', { value: 9000, unit: 'px2', range: [8000, 10_000], bound: null })
    const noScale = renderToStaticMarkup(<Situation analysis={{ ...analysis([px]), scale_m: null }} underSmoke={[]} />)
    expect(tiles(noScale)).toEqual([])
    expect(noScale).toContain('Sin escala, la imagen no da hectáreas.')
    const low = layer('burned_area', ha(102, [80, 130]), ['low'])
    const noFire = renderToStaticMarkup(<Situation analysis={analysis([low])} underSmoke={[]} />)
    expect(tiles(noFire)).toEqual([])
    expect(noFire).toContain('no se detecta ningún incendio')
  })
})

function makeAnalysisSettlement() {
  return {
    name: 'Piedralaves',
    lonlat: [-4.69, 40.31] as [number, number],
    distance: { value: 880, unit: 'm' as const, range: [870, 890] as [number, number], bound: null },
    bearing_deg: 282,
    front_lonlat: [-4.68, 40.31] as [number, number],
    population: null,
    population_year: 2024,
    in_burned_area: false,
  }
}
