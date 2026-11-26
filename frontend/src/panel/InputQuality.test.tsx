// @vitest-environment jsdom
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { AcquisitionDate, Analysis } from '@/api/types'
import { makeAnalysis } from '@/viewer/fixtures'

import { InputQuality } from './InputQuality'

let root: Root
let page: HTMLElement

function show(analysis: Analysis) {
  act(() => root.render(<InputQuality analysis={analysis} />))
}

/** La fila «Fecha» de la ficha: su icono de estado, su valor y su nota. */
function dateRow() {
  const row = [...page.querySelectorAll('li')].find((li) => li.children[1]?.textContent === 'Fecha')!
  const [status, , value, note] = [...row.children].map((c) => c as HTMLElement)
  return { status: status?.getAttribute('aria-label'), value: value?.textContent, note: note?.textContent ?? null }
}

const withDate = (acquisition_date: AcquisitionDate | null, located = false): Analysis => ({
  ...makeAnalysis(),
  acquisition_date,
  georeference: located
    ? {
        source: 'file',
        crs: 'EPSG:32630',
        transform: [20, 0, 333900, 0, -20, 4496200],
        corners_lonlat: [
          [-4.95, 40.6],
          [-4.05, 40.6],
          [-4.05, 40.15],
          [-4.95, 40.15],
        ],
        residual_m: null,
        inliers: null,
        reference_scene: null,
      }
    : null,
})

beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  page = document.body.appendChild(document.createElement('div'))
  root = createRoot(page)
})

afterEach(() => {
  act(() => root.unmount())
  page.remove()
  vi.unstubAllGlobals()
})

describe('la fecha en la ficha de la entrada', () => {
  it('con la hora de los metadatos, conocida y en hora peninsular', () => {
    show(withDate({ value: '2026-07-24', source: 'file', time: { utc: '11:20:00', source: 'file' } }, true))
    expect(dateRow()).toEqual({
      status: 'conocido',
      value: '24 . 07 . 2026 · 13:20 hora peninsular',
      note: 'Fecha de los metadatos. Hora: 11:20 UTC, de los metadatos.',
    })
  })

  it('con la hora de paso de Sentinel-2, aproximada, y sin coordenadas dice que es la de Madrid', () => {
    show(withDate({ value: '2026-07-24', source: 'declared', time: { utc: '11:15:00', source: 'approximate' } }))
    expect(dateRow()).toEqual({
      status: 'aproximado',
      value: '24 . 07 . 2026 · ≈ 13:15 hora peninsular',
      note:
        'Fecha declarada. Hora: ≈ 11:15 UTC, la de paso de Sentinel-2 por Madrid, al cuarto de hora: sin ' +
        'coordenadas, no se sabe la zona.',
    })
  })

  it('situada en el mapa, la hora aproximada es la de su zona', () => {
    show(withDate({ value: '2026-07-24', source: 'declared', time: { utc: '11:15:00', source: 'approximate' } }, true))
    expect(dateRow().note).toBe(
      'Fecha declarada. Hora: ≈ 11:15 UTC, la de paso de Sentinel-2 por la zona, al cuarto de hora.',
    )
  })

  it('sin fecha, falta', () => {
    show(withDate(null))
    expect(dateRow()).toEqual({ status: 'falta', value: 'falta', note: null })
  })
})
