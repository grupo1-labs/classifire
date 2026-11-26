// @vitest-environment jsdom
import { act, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import type { Analysis, Contours, ExternalSource, Extra, Measure, NewBurnedArea as Data } from '@/api/types'
import { makeAnalysis } from '@/viewer/fixtures'

import { NewBurnedArea } from './NewBurnedArea'

const ha = (value: number, range: [number, number]): Measure => ({ value, unit: 'ha', range, bound: null })
const NONE: Contours = { pixel: { type: 'FeatureCollection', features: [] }, lonlat: null }

/** El 24 jul desde el 23, como lo mide el extra con las bandas. */
const DATA: Data = {
  previous_scene: {
    name: 'sierra-oeste-2026/2026-07-23_S2A',
    acquisition_date: { value: '2026-07-23', source: 'file', time: { utc: '11:10:20', source: 'file' } },
  },
  method: 'prueba',
  contours: NONE,
  measures: {
    area: ha(4880.6, [4246.7, 5635.2]),
    perimeter: { value: 250_000, unit: 'm', range: null, bound: 'lower' },
    by_level: [],
    component_count: 120,
    components: [],
  },
  unseen: {
    contours: NONE,
    area: ha(9150.3, [8899.6, 9401.1]),
    no_data_area: ha(9113.4, [8870.2, 9360.5]),
    cloud_area: ha(36.9, [20.1, 60.3]),
  },
  direction: { toward_deg: 41.2, from_lonlat: [-4.341, 40.264], to_lonlat: [-4.306, 40.296] },
}

function analysis(extra: Partial<Extra>, data: Data | null, sources: ExternalSource[] = ['previous_scene']): Analysis {
  const entry: Extra = { name: 'new_burned_area', status: 'done', reason: null, seconds: 2.4, ...extra }
  return { ...makeAnalysis([], [entry]), external_sources: sources, new_burned_area: data }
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

function show(node: ReactNode) {
  const root = createRoot(page)
  act(() => root.render(node))
  return root
}

/** Cada fila: su rótulo y su cifra. */
function rows(): [string | null, string | null | undefined][] {
  return [...page.querySelectorAll('dt')].map((dt) => [dt.textContent, dt.nextElementSibling?.textContent])
}

it('el área nueva con su horquilla, desde cuándo, lo que no se vio y hacia dónde ha crecido', () => {
  const root = show(<NewBurnedArea analysis={analysis({}, DATA)} />)
  expect(page.querySelector('h3')?.textContent).toBe('Área nueva')
  // El día y la hora peninsular de la escena anterior: 11:10 UTC son las 13:10 en verano.
  expect(rows()).toEqual([
    ['Área', '4.881 ha (4.247–5.635)'],
    ['Desde', '23 jul, 13:10'],
    ['Sin ver entonces', '9.150 ha (8.900–9.401)'],
    ['Rumbo', 'hacia el NE'],
  ])
  expect(page.textContent).toContain('9.113 ha sin dato y 36,9 ha bajo nubes o humo')
  act(() => root.unmount())
})

it('sin nada que no se viera ni rumbo, solo el área y desde cuándo', () => {
  const { unseen } = DATA
  const zero = ha(0, [0, 0])
  const whole: Data = {
    ...DATA,
    direction: null,
    unseen: { ...unseen, area: zero, no_data_area: zero, cloud_area: zero },
  }
  const root = show(<NewBurnedArea analysis={analysis({}, whole)} />)
  expect(rows().map(([label]) => label)).toEqual(['Área', 'Desde'])
  expect(page.textContent).not.toContain('sin dato')
  act(() => root.unmount())
})

it('mientras su extra se ejecuta lo dice, y si no aplica, por qué, con el comando que lo arregla', () => {
  let root = show(<NewBurnedArea analysis={analysis({ status: 'pending', seconds: null }, null)} />)
  expect(page.textContent).toContain('Midiendo el área nueva desde la escena anterior…')
  act(() => root.unmount())

  root = show(<NewBurnedArea analysis={analysis({ status: 'pending', seconds: null }, null)} stalled />)
  expect(page.textContent).toContain('Sin respuesta')
  act(() => root.unmount())

  const reason =
    'falta una escena Sentinel-2 anterior de la zona. Para arreglarlo: uv run scripts/descargar_escenas.py ' +
    'data/external/sentinel2/zona-40.38N-4.50O 2026-07-19 2026-07-20 2026-07-21 2026-07-22 2026-07-23 ' +
    '--bbox -4.964 40.137 -4.042 40.612'
  root = show(<NewBurnedArea analysis={analysis({ status: 'not_applicable', reason }, null)} />)
  expect(page.textContent).toContain(`No aplica: ${reason}`)
  act(() => root.unmount())
})

it('sin permiso para la escena anterior no se enseña', () => {
  const reason = 'necesita permiso para usar la escena anterior (datos externos)'
  const root = show(<NewBurnedArea analysis={analysis({ status: 'not_applicable', reason }, null, [])} />)
  expect(page.innerHTML).toBe('')
  act(() => root.unmount())
})
