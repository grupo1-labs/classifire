// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import type { IntenseComponent, Intensity, Layer, Level, Measure } from '@/api/types'
import { makeLayer } from '@/viewer/fixtures'

import { MeasuresList } from './MeasuresList'

const ha = (value: number, range: [number, number]): Measure => ({ value, unit: 'ha', range, bound: null })

/** Una capa con sus medidas: el área acumulada de cada nivel que se le pide, en hectáreas y con su horquilla. */
function measured(kind: Layer['kind'], areas: Partial<Record<Level, Measure>>, total: Measure): Layer {
  const levels = Object.keys(areas) as Level[]
  return {
    ...makeLayer(kind, levels),
    measures: {
      area: total,
      perimeter: { value: 40636.6, unit: 'm', range: null, bound: 'lower' },
      by_level: levels.map((level) => ({ level, area: areas[level]! })),
      component_count: 63,
      components: [],
    },
  }
}

let page: HTMLElement

beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  page = document.body.appendChild(document.createElement('div'))
})

afterEach(() => {
  page.remove()
  vi.unstubAllGlobals()
})

/** Cada fila del panel: su rótulo y su cifra. */
function rows(): [string | null, string | null | undefined][] {
  return [...page.querySelectorAll('dt')].map((dt) => [dt.textContent, dt.nextElementSibling?.textContent])
}

it('el humo no tiene filas por nivel: su área ya es la de la zona potencialmente oculta', () => {
  const root = createRoot(page)
  const burned = ha(14439.04, [13035.72, 15968.4])
  const smoke = ha(60968.52, [59221.08, 62695.12])
  const layers = [
    measured('burned_area', { high: ha(6713.92, [3871.92, 9993.4]), nominal: burned }, burned),
    measured('smoke', { nominal: smoke }, smoke),
  ]
  act(() => root.render(<MeasuresList layers={layers} />))
  expect(rows().map(([label]) => label)).toEqual([
    'Área',
    'probable',
    'probable o posible',
    'Perímetro',
    'Trozos',
    'Área',
    'Perímetro',
    'Trozos',
  ])
  act(() => root.unmount())
})

it('con el perímetro del incendio, el área quemada da su línea en km y sus partes, y lo quemado que queda fuera', () => {
  // La línea está definida, no es un borde natural: sin «≥». El fuego activo sigue con su perímetro.
  const root = createRoot(page)
  const burned = ha(32876.9, [30100, 35600])
  const line: Layer['fire_perimeter'] = {
    pixel: { type: 'MultiPolygon', coordinates: [] },
    lonlat: null,
    length: { value: 637_996, unit: 'm', range: [612_798, 640_100], bound: null },
    parts: 12,
    outside: ha(487.1, [301.5, 1020.4]),
    method: 'prueba',
  }
  const fire = ha(155.44, [71.44, 264.88])
  const layers = [
    { ...measured('burned_area', { high: ha(20000, [18000, 22000]), nominal: burned }, burned), fire_perimeter: line },
    measured('active_fire', { high: fire }, fire),
  ]
  act(() => root.render(<MeasuresList layers={layers} />))
  expect(rows()).toEqual([
    ['Área', '32.877 ha (30.100–35.600)'],
    ['probable', '20.000 ha (18.000–22.000)'],
    ['probable o posible', '32.877 ha (30.100–35.600)'],
    ['Perímetro del incendio', '638 km (613–640), 12 partes'],
    ['quemado fuera de la línea', '487 ha (302–1.020)'],
    ['Trozos', '63'],
    ['Área', '155 ha (71–265)'],
    ['alto', '155 ha (71–265)'],
    ['Perímetro', '≥ 40.637 m'],
    ['Trozos', '63'],
  ])
  act(() => root.unmount())
})

it('cada nivel lleva su horquilla y cuenta también los más seguros, para que nadie los sume', () => {
  // El área de un nivel es la acumulada, así que la del más bajo es la de la capa.
  const root = createRoot(page)
  const total = ha(155.44, [71.44, 264.88])
  const fire = measured('active_fire', { high: ha(67.2, [22.4, 151.96]), nominal: ha(96.04, [35, 197]), low: total }, total)
  act(() => root.render(<MeasuresList layers={[fire]} />))
  expect(rows()).toEqual([
    ['Área', '155 ha (71–265)'],
    ['alto', '67,2 ha (22,4–152)'],
    ['alto o medio', '96 ha (35–197)'],
    ['alto, medio o bajo', '155 ha (71–265)'],
    ['Perímetro', '≥ 40.637 m'],
    ['Trozos', '63'],
  ])
  act(() => root.unmount())
})

const px2 = (value: number, range: [number, number]): Measure => ({ value, unit: 'px2', range, bound: null })

/** Un trozo de fuego con su área y sus píxeles de intensidad alta (nulo sin clases). */
function piece(area: Measure, high: number | null): IntenseComponent {
  return { area, centroid_px: [1, 1], centroid_lonlat: null, bbox_px: [0, 0, 2, 2], high_pixels: high }
}

function withIntensity(intensity: Intensity): Layer {
  const total = px2(7, [0, 15])
  return { ...measured('active_fire', { high: total }, total), intensity }
}

/** El título de la lista de los trozos más intensos y sus filas. */
function pieces(): { title: string | null | undefined; rows: (string | null)[] } {
  const list = page.querySelector('ol')
  return { title: list?.getAttribute('aria-label'), rows: [...(list?.children ?? [])].map((li) => li.textContent) }
}

it('el fuego enseña su intensidad relativa: el área de cada clase y los trozos más intensos', () => {
  const root = createRoot(page)
  const fire = withIntensity({
    method: 'Intensidad relativa por el B12 de la SWIR (R03)',
    reason: null,
    by_class: [
      { intensity: 'high', area: px2(2, [0, 12]) },
      { intensity: 'medium', area: px2(6, [0, 15]) },
      { intensity: 'low', area: px2(7, [0, 15]) },
    ],
    most_intense: [piece(px2(3, [1, 15]), 3), piece(px2(6, [0, 24]), 0)],
  })
  act(() => root.render(<MeasuresList layers={[fire]} />))
  // Como los niveles, el área de una clase cuenta también las más intensas: nadie las suma.
  expect(rows().slice(-3)).toEqual([
    ['intensidad alta', '2 px² (0–12)'],
    ['alta o media', '6 px² (0–15)'],
    ['alta, media o baja', '7 px² (0–15)'],
  ])
  expect(pieces()).toEqual({
    title: 'Los 2 trozos más intensos',
    rows: ['3 px de intensidad alta · 3 px² (1–15)', '0 px de intensidad alta · 6 px² (0–24)'],
  })
  expect(page.textContent).toContain('no es temperatura ni potencia')
  act(() => root.unmount())
})

it('sin clases de intensidad dice por qué y los trozos van solo por su tamaño', () => {
  const root = createRoot(page)
  const reason = 'SWIR en JPEG: la compresión baja los 255, así que no hay clases de intensidad.'
  const fire = withIntensity({
    method: 'Intensidad relativa sin clases',
    reason,
    by_class: [],
    most_intense: [piece(px2(6, [0, 24]), null)],
  })
  act(() => root.render(<MeasuresList layers={[fire]} />))
  expect(rows().map(([label]) => label)).not.toContain('intensidad alta')
  expect(page.textContent).toContain(reason)
  // Solo por tamaño: la lista no se llama "más intensos".
  expect(pieces()).toEqual({ title: 'El trozo más grande', rows: ['6 px² (0–24)'] })
  act(() => root.unmount())
})

it('una capa sin intensidad, como las de antes del contrato 1.3.0, no enseña el bloque', () => {
  const root = createRoot(page)
  const total = px2(7, [0, 15])
  act(() => root.render(<MeasuresList layers={[measured('active_fire', { high: total }, total)]} />))
  expect(page.textContent).not.toContain('Intensidad relativa')
  act(() => root.unmount())
})

it('un solo trozo con clases se llama en singular', () => {
  const root = createRoot(page)
  const fire = withIntensity({
    method: 'Intensidad relativa por el B12 de la SWIR (R03)',
    reason: null,
    by_class: [{ intensity: 'high', area: px2(2, [0, 12]) }],
    most_intense: [piece(px2(2, [0, 12]), 2)],
  })
  act(() => root.render(<MeasuresList layers={[fire]} />))
  expect(pieces().title).toBe('El trozo más intenso')
  act(() => root.unmount())
})

it('sin fuego no hay nada que ordenar y el bloque no sale', () => {
  const root = createRoot(page)
  const fire = withIntensity({ method: 'Intensidad relativa', reason: null, by_class: [], most_intense: [] })
  act(() => root.render(<MeasuresList layers={[fire]} />))
  expect(page.textContent).not.toContain('Intensidad relativa')
  act(() => root.unmount())
})
