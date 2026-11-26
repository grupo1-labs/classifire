import {
  createExpression,
  featureFilter,
  type FilterSpecification,
  type StylePropertySpecification,
} from '@maplibre/maplibre-gl-style-spec'
import { describe, expect, it } from 'vitest'

import type { PrecomputedLayers, WindGrid } from '@/capas'

import { MAP_INITIAL } from './mapControls'
import {
  type MapStep,
  pairToggles,
  roadOpacity,
  settlementStyle,
  stepFilters,
  stepLayers,
  stepWind,
} from './stepView'

const DAY: MapStep = { kind: 'day', day: '2026-07-24' }
const IMAGE: MapStep = { kind: 'image' }
const MODEL_6: MapStep = { kind: 'model', hours: 6 }

/** Si un filtro de MapLibre deja pasar una línea o un punto con estas propiedades, evaluado como lo hace MapLibre. */
const passes = (filter: FilterSpecification, properties: Record<string, unknown>, type: 1 | 2 = 2) =>
  featureFilter(filter, 'filter').filter({ zoom: 10 }, { type, properties } as never)

const SPEC = {
  type: 'string',
  'property-type': 'data-driven',
  expression: { interpolated: false, parameters: ['zoom', 'feature'] },
} as unknown as StylePropertySpecification
/** Lo que da una expresión de MapLibre para un punto con estas propiedades. */
function evaluate(expression: unknown, properties: Record<string, unknown>): unknown {
  const parsed = createExpression(expression, 'layout', SPEC)
  if (parsed.result !== 'success') throw new Error(JSON.stringify(parsed.value))
  return parsed.value.evaluate({ zoom: 10 }, { type: 1, properties } as never)
}

describe('las capas de cada paso de la línea de tiempo', () => {
  it('en la imagen y en lo modelado, las del par como las enciende «Capas»', () => {
    expect(pairToggles(IMAGE, MAP_INITIAL)).toEqual(MAP_INITIAL)
    expect(pairToggles(MODEL_6, MAP_INITIAL)).toEqual(MAP_INITIAL)
  })

  it('en un día anterior, sin las del par: siguen los núcleos, las carreteras, el contexto, el viento y la cuadrícula', () => {
    const day = pairToggles(DAY, { ...MAP_INITIAL, rings: true, saved: true })
    expect(day).toMatchObject({ firePerimeter: false, burned: false, saved: false, fire: false, smoke: false, rings: false })
    expect(day).toMatchObject({ nearby: true, roads: true, water: true, windGround: true, grid: true })
  })

  it('las capas propias: las del día con lo encendido, el perímetro del par de referencia y las bandas en lo modelado', () => {
    expect(stepLayers(DAY, MAP_INITIAL)).toEqual({
      dayBurned: true,
      dayBorder: true,
      dayFire: true,
      daySmoke: true,
      perimeterReference: true,
      propagation: false,
    })
    expect(stepLayers(DAY, { ...MAP_INITIAL, fire: false, firePerimeter: false })).toMatchObject({
      dayFire: false,
      dayBorder: true,
      perimeterReference: false,
    })
    expect(Object.values(stepLayers(IMAGE, MAP_INITIAL)).some(Boolean)).toBe(false)
    expect(stepLayers(MODEL_6, MAP_INITIAL)).toMatchObject({ propagation: true, dayBurned: false })
  })

  it('las carreteras, tenues en un día anterior', () => {
    expect([roadOpacity(IMAGE), roadOpacity(MODEL_6), roadOpacity(DAY)]).toEqual([1, 1, 0.4])
  })
})

describe('los filtros de cada paso', () => {
  it('un día anterior: el borde y el frente de su día, no los de otro', () => {
    const { dayBorder, dayFront } = stepFilters(DAY)
    expect(passes(dayBorder, { kind: 'perimeter', date: '2026-07-24' })).toBe(true)
    expect(passes(dayBorder, { kind: 'perimeter', date: '2026-07-23' })).toBe(false)
    expect(passes(dayBorder, { kind: 'active_front', date: '2026-07-24' })).toBe(false)
    expect(passes(dayFront, { kind: 'active_front', date: '2026-07-24' })).toBe(true)
    expect(passes(stepFilters(IMAGE).dayBorder, { kind: 'perimeter', date: '2026-07-24' })).toBe(false)
  })

  it('lo modelado: las isocronas hasta su hora, rotulada y más gruesa la suya', () => {
    const { isochrones, isochroneLabels, isochroneWidth } = stepFilters(MODEL_6)
    expect([3, 6, 12].map((hours) => passes(isochrones, { hours }))).toEqual([true, true, false])
    expect([3, 6, 12].map((hours) => passes(isochroneLabels, { hours }))).toEqual([false, true, false])
    const width = (hours: number) => {
      const parsed = createExpression(isochroneWidth, 'paint', {
        type: 'number',
        'property-type': 'data-driven',
        expression: { interpolated: false, parameters: ['zoom', 'feature'] },
      } as unknown as StylePropertySpecification)
      if (parsed.result !== 'success') throw new Error('expresión')
      return parsed.value.evaluate({ zoom: 10 }, { type: 2, properties: { hours } } as never)
    }
    expect([width(3), width(6)]).toEqual([1.5, 3])
    expect(passes(stepFilters(IMAGE).isochrones, { hours: 3 })).toBe(false)
  })

  it('los núcleos: los alcanzados hasta la hora del paso, en naranja, con su llegada y entre los primeros rótulos', () => {
    const near = { arrival: 120, rank: 9, candidate: false, label: 'l', name: 'n', arrivalLabel: 'a', diamond: 'd' }
    const later = { ...near, arrival: 600 }
    const burning = { ...near, arrival: 0, diamond: 'nearby-diamond-inside' }
    const model = settlementStyle(MODEL_6, 3)
    expect(evaluate(model.diamond, near)).toBe('nearby-diamond-reached')
    expect(evaluate(model.diamond, later)).toBe('d')
    expect(evaluate(model.diamond, burning)).toBe('nearby-diamond-inside')
    expect(evaluate(model.label, near)).toBe('a')
    expect(evaluate(model.label, later)).toBe('l')
    expect(passes(model.first, near, 1)).toBe(true)
    expect(passes(model.rest, { ...near, candidate: true }, 1)).toBe(false)
    expect(passes(model.first, later, 1)).toBe(false)
  })

  it('los núcleos en la imagen: su rótulo y sus puestos; en un día anterior, solo el nombre', () => {
    const settlement = { arrival: 120, rank: 1, candidate: true, label: 'l', name: 'n', arrivalLabel: 'a', diamond: 'd' }
    const image = settlementStyle(IMAGE, 3)
    expect(evaluate(image.label, settlement)).toBe('l')
    expect(evaluate(image.diamond, settlement)).toBe('d')
    expect(passes(image.first, settlement, 1)).toBe(true)
    expect(passes(image.rest, { ...settlement, rank: 5 }, 1)).toBe(true)
    expect(evaluate(settlementStyle(DAY, 3).label, settlement)).toBe('n')
  })
})

describe('el viento de cada paso', () => {
  const grid = (utc: string): WindGrid => ({
    lats: [40],
    lons: [-4],
    paso: 0.2,
    fuente: 'ECMWF',
    utc,
    suelo: { u: [1], v: [1] },
    alto: { u: [2], v: [2] },
  })
  const layers = {
    roads: null,
    wind: { ...grid('11:15'), analysis_id: 'x' },
    propagation: { wind: { '3': grid('14:15'), '6': grid('17:15') } },
    timeline: { days: [{ date: '2026-07-24', wind: grid('11:00') }] },
  } as unknown as PrecomputedLayers

  it('el del par en la imagen, el de su hora en lo modelado y el de su día en un día anterior', () => {
    expect(stepWind(IMAGE, layers)?.utc).toBe('11:15')
    expect(stepWind(MODEL_6, layers)?.utc).toBe('17:15')
    expect(stepWind(DAY, layers)?.utc).toBe('11:00')
    expect(stepWind({ kind: 'model', hours: 24 }, layers)).toBeNull()
    expect(stepWind(IMAGE, null)).toBeNull()
  })
})
