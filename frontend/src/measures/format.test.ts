import { describe, expect, it } from 'vitest'

import type { Measure } from '@/api/types'

import { formatFirePerimeter, formatMeasure, levelLabel } from './format'

const m = (value: number, unit: Measure['unit'], extra: Partial<Measure> = {}): Measure => ({
  value,
  unit,
  range: null,
  bound: null,
  ...extra,
})

describe('formatMeasure', () => {
  it('lleva la unidad y la horquilla, con miles en castellano', () => {
    expect(formatMeasure(m(19147.2, 'ha', { range: [15804, 23016] }))).toBe('19.147 ha (15.804–23.016)')
  })
  it('agrupa también los miles de cuatro cifras', () => expect(formatMeasure(m(9586, 'px2'))).toBe('9.586 px²'))
  it('las áreas pequeñas llevan decimales', () => expect(formatMeasure(m(2.345, 'ha'))).toBe('2,3 ha'))
  it('una cota lleva su signo', () => expect(formatMeasure(m(3, 'm', { bound: 'lower' }))).toBe('≥ 3 m'))
})

describe('formatFirePerimeter', () => {
  it('en km, con su horquilla y sin cota, y cuántas partes rodea', () => {
    const length = m(638_400, 'm', { range: [612_200, 640_100] })
    expect(formatFirePerimeter({ length, parts: 12 })).toBe('638 km (612–640), 12 partes')
  })
  it('una línea corta lleva un decimal, y una sola parte va en singular', () => {
    const length = m(61_181, 'm', { range: [59_866, 61_181] })
    expect(formatFirePerimeter({ length, parts: 1 })).toBe('61,2 km (59,9–61,2), 1 parte')
  })
  it('sin escala, en píxeles', () => {
    const length = m(4765.3, 'px', { range: [4700, 4830.6] })
    expect(formatFirePerimeter({ length, parts: 24 })).toBe('4.765 px (4.700–4.831), 24 partes')
  })
})

describe('levelLabel', () => {
  it('nombra los niveles del área quemada y del fuego', () => {
    expect(levelLabel('burned_area', 'high')).toBe('probable')
    expect(levelLabel('burned_area', 'nominal')).toBe('posible')
    expect(levelLabel('active_fire', 'nominal')).toBe('medio')
  })
  it('el humo no tiene niveles: con cualquiera, es la zona potencialmente oculta', () => {
    for (const level of ['high', 'nominal', 'low'] as const) {
      expect(levelLabel('smoke', level)).toBe('zona potencialmente oculta')
    }
  })
})
