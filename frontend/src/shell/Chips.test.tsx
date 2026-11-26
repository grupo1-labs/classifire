// @vitest-environment jsdom
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { AcquisitionDate, Analysis } from '@/api/types'
import { makeAnalysis, makeLayer } from '@/viewer/fixtures'

import { Chips } from './Chips'

let root: Root
let page: HTMLElement

/** De los metadatos: la de las bandas del 24 jul. */
const FROM_FILE: AcquisitionDate = { value: '2026-07-24', source: 'file', time: { utc: '11:20:00', source: 'file' } }
/** Un par PNG con la fecha declarada: la hora de paso de Sentinel-2 por Madrid. */
const APPROXIMATE: AcquisitionDate = {
  value: '2026-07-24',
  source: 'declared',
  time: { utc: '11:15:00', source: 'approximate' },
}

function show(analysis: Partial<Analysis>, now = '2026-07-24T14:00:00Z') {
  vi.setSystemTime(new Date(now))
  act(() => root.render(<Chips analysis={{ ...makeAnalysis(), ...analysis }} />))
}

const chips = () => [...page.querySelectorAll('.chip')].map((c) => (c.textContent ?? '').replace(/\s+/g, ' ').trim())

beforeEach(() => {
  vi.useFakeTimers()
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  page = document.body.appendChild(document.createElement('div'))
  root = createRoot(page)
})

afterEach(() => {
  act(() => root.unmount())
  page.remove()
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

describe('la imagen y su edad, en las fichas de estado', () => {
  it('la imagen en grupo fecha-hora, con la fecha y la hora peninsular, y cuánto hace', () => {
    show({ acquisition_date: FROM_FILE }) // las 16:00 en Madrid
    expect(chips().slice(0, 2)).toEqual(['Imagen 241120Z JUL 26 24.07.2026 · 13:20 h. pen.', 'hace 2 h 40 min'])
  })

  it('con la hora de paso de Sentinel-2, lo aproximado sale al pasar por encima', () => {
    show({ acquisition_date: APPROXIMATE })
    expect(chips().slice(0, 2)).toEqual(['Imagen 241115Z JUL 26 24.07.2026 · 13:15 h. pen.', 'hace ≈ 2 h 45 min'])
    const title = page.querySelector('.chip')?.getAttribute('title')
    expect(title).toContain('≈ 11:15 UTC')
    expect(title).toContain('paso de Sentinel-2')
  })

  it('sin fecha dice «fecha desconocida» y no inventa la edad', () => {
    show({ acquisition_date: null })
    expect(chips()[0]).toBe('Imagen · fecha desconocida')
    expect(chips().join(' ')).not.toContain('hace')
  })

  it('la hora peninsular es la de invierno o la de verano, según el día', () => {
    show({ acquisition_date: { ...FROM_FILE, value: '2026-01-15' } }, '2026-01-15T12:00:00Z')
    expect(chips()[0]).toBe('Imagen 151120Z ENE 26 15.01.2026 · 12:20 h. pen.')
  })

  it.each([
    ['2026-07-24T11:20:30Z', 'hace menos de 1 min'],
    ['2026-07-24T12:00:00Z', 'hace 40 min'],
    ['2026-07-24T13:20:00Z', 'hace 2 h'],
    ['2026-07-25T12:00:00Z', 'hace 1 día'],
    ['2026-10-16T09:00:00Z', 'hace 83 d'],
  ])('la edad va en minutos, horas o días: a las %s, «%s»', (now, age) => {
    show({ acquisition_date: FROM_FILE }, now)
    expect(chips()[1]).toBe(age)
  })

  it('con el reloj del equipo antes que la imagen, no da edad; y la edad sigue al reloj', () => {
    show({ acquisition_date: FROM_FILE }, '2026-07-24T10:00:00Z')
    expect(chips().join(' ')).not.toContain('hace')
    show({ acquisition_date: FROM_FILE }, '2026-07-24T14:00:00Z')
    act(() => vi.advanceTimersByTime(60_000))
    expect(chips()[1]).toBe('hace 2 h 41 min')
  })
})

describe('cuánto se fía, en las fichas de estado', () => {
  const geo = {
    source: 'registration' as const,
    crs: 'EPSG:4326',
    transform: [1, 0, 0, 0, -1, 0] as [number, number, number, number, number, number],
    corners_lonlat: [
      [-4.9, 40.8],
      [-3.5, 40.8],
      [-3.5, 40.1],
      [-4.9, 40.1],
    ] as [[number, number], [number, number], [number, number], [number, number]],
    residual_m: 10.92,
    inliers: 1456,
    reference_scene: 'Sierra Oeste 16 jul',
  }

  it('situado por registro, con su residuo y sus puntos; el sensor y la escala; el aviso del humo', () => {
    const smoke = {
      ...makeLayer('smoke', ['nominal']),
      measures: {
        area: { value: 1000, unit: 'ha' as const, range: [900, 1100] as [number, number], bound: null },
        perimeter: { value: 1, unit: 'm' as const, range: null, bound: 'lower' as const },
        by_level: [],
        component_count: 1,
        components: [],
      },
    }
    show({
      georeference: geo,
      scale_m: 12.346,
      source: { true_color_name: 'x_Sentinel-2_L2A_True_color.jpg', swir_name: 'x_L2A_SWIR.jpg', input_variant: null },
      layers: [smoke],
    })
    expect(chips()).toContain('Situado · ±11 m 1.456 puntos')
    expect(chips()).toContain('Sentinel-2 L2A 12,35 m/px')
    expect(chips()).toContain('Humo: la cifra puede quedarse corta')
  })

  it('sin situar dice por qué, y mientras se sitúa, lo dice', () => {
    show({ extras: [{ name: 'registration', status: 'not_applicable', reason: 'no se reconoce la zona', seconds: null }] })
    expect(chips()).toContain('Sin situar no se reconoce la zona')
    expect(chips()).toContain('Sentinel-2 sin escala')
    show({ extras: [{ name: 'registration', status: 'pending', reason: null, seconds: null }] })
    expect(chips()).toContain('Situando en el mapa…')
  })
})
