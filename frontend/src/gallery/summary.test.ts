import { describe, expect, it } from 'vitest'

import type { Analysis, Layer, Measure } from '@/api/types'
import { makeAnalysis, makeLayer } from '@/viewer/fixtures'

import { summarize } from './summary'

const ha = (value: number): Measure => ({ value, unit: 'ha', range: [value * 0.9, value * 1.1], bound: null })

function layer(kind: Layer['kind'], area: Measure): Layer {
  return {
    ...makeLayer(kind, ['nominal']),
    measures: { area, perimeter: area, by_level: [], component_count: 1, components: [] },
  }
}

describe('el resumen de un resultado en «Abrir un resultado»', () => {
  it('la toma en hora peninsular, las hectáreas quemadas, el fuego activo y los núcleos cercanos', () => {
    const analysis: Analysis = {
      ...makeAnalysis([layer('burned_area', ha(31_525.3)), layer('active_fire', ha(184.7))]),
      acquisition_date: { value: '2026-07-26', source: 'declared', time: { utc: '11:15:00', source: 'approximate' } },
      nearby: { radius_m: 10_000, attribution: 'IGN', settlements: new Array(60).fill(null) },
    }
    expect(summarize(analysis)).toEqual({
      taken: '26.07.2026 · 13:15 h. pen.',
      figures: '≈ 31.500 ha quemadas · fuego 185 ha · 60 núcleos',
    })
  })

  it('sin escala no da hectáreas, y sin incendio lo dice', () => {
    const px = { value: 900, unit: 'px2' as const, range: [800, 1000] as [number, number], bound: null }
    expect(summarize(makeAnalysis([layer('burned_area', px)])).figures).toBe('sin escala: sin hectáreas')
    const none = { ...layer('burned_area', ha(3)), contours: makeLayer('burned_area', ['low']).contours }
    expect(summarize(makeAnalysis([none])).figures).toBe('sin incendio detectado')
    expect(summarize(makeAnalysis()).taken).toBeNull()
  })
})
