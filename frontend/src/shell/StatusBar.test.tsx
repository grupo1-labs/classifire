// @vitest-environment jsdom
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { Analysis } from '@/api/types'
import { makeAnalysis, makeContextLayer } from '@/viewer/fixtures'

import { setCursor, setCursorWindSource } from './cursor'
import { StatusBar } from './StatusBar'

let root: Root
let page: HTMLElement

function show(analysis: Analysis | null, isStatic = false, onHelp?: () => void) {
  act(() => root.render(<StatusBar analysis={analysis} isStatic={isStatic} onHelp={onHelp} />))
}

const shown = () => page.textContent ?? ''

beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  page = document.body.appendChild(document.createElement('div'))
  root = createRoot(page)
})

afterEach(() => {
  act(() => root.unmount())
  page.remove()
  act(() => setCursor(null))
  vi.unstubAllGlobals()
})

describe('el pie', () => {
  it('dice dónde se procesa: en este equipo y sin conexión, o la versión pública', () => {
    show(null)
    expect(shown()).toContain('Sin conexión · procesado en este equipo')
    show(null, true)
    expect(shown()).toContain('Versión web')
    expect(shown()).not.toContain('procesado en este equipo')
  })

  it('no enseña el identificador ni el contrato del análisis abierto: van en la ficha de la entrada', () => {
    show(null)
    expect(shown()).not.toContain('Análisis')
    show({ ...makeAnalysis(), id: '9cbe1b50cfa547fb', schema_version: '1.2.0' })
    expect(shown()).not.toContain('9cbe1b50cfa547fb')
    expect(shown()).not.toContain('contrato')
  })

  it('cita las fuentes: Sentinel-2 siempre, y las externas que se ven; Copernicus EMS ya no', () => {
    show(makeAnalysis())
    expect(shown()).toContain('Sentinel-2 (ESA/Copernicus)')
    show({ ...makeAnalysis(), external_sources: ['reference_library', 'basemap', 'ems'] })
    expect(shown()).toContain('Sentinel-2 (ESA/Copernicus) · PNOA © IGN')
    expect(shown()).not.toContain('Copernicus EMS')
    show({
      ...makeAnalysis(),
      external_sources: ['settlements'],
      context_layers: [makeContextLayer('urban')],
    })
    expect(shown()).toContain('Sentinel-2 (ESA/Copernicus) · Núcleos © IGN · INE · © OpenStreetMap')
  })

  it('enseña el cursor sobre el mapa en MGRS y en latitud y longitud', () => {
    show(makeAnalysis())
    expect(shown()).toContain('—')
    act(() => setCursor({ lng: -4.697563683590552, lat: 40.31596423526065 }))
    expect(shown()).toContain('30T UK 5576 6420 · 40,3160° N  4,6976° O')
    act(() => setCursor(null))
    expect(shown()).not.toContain('° N')
  })

  it('«? atajos» abre la ayuda', () => {
    const onHelp = vi.fn()
    show(makeAnalysis(), false, onHelp)
    act(() => page.querySelector<HTMLButtonElement>('.keys')!.click())
    expect(onHelp).toHaveBeenCalledOnce()
  })
})

describe('el viento bajo el cursor, en el pie y no en la leyenda', () => {
  // Del sur a 10 km/h a 10 m; del este a 30 km/h a ~1.500 m.
  const grid = {
    lats: [40, 41],
    lons: [-4, -3],
    paso: 1,
    suelo: { u: [0, 0, 0, 0], v: [10, 10, 10, 10] },
    alto: { u: [-30, -30, -30, -30], v: [0, 0, 0, 0] },
  }
  afterEach(() => act(() => setCursorWindSource(null)))

  it('su velocidad y de dónde viene, a 10 m y, con su capa encendida, a ~1.500 m; fuera de la malla, nada', () => {
    show(null)
    act(() => {
      setCursorWindSource({ grid, levels: ['ground'] })
      setCursor({ lng: -3.5, lat: 40.5 })
    })
    expect(shown()).toContain('viento 10 km/h del S')
    expect(shown()).not.toContain('1.500 m')
    act(() => setCursorWindSource({ grid, levels: ['ground', 'aloft'] }))
    expect(shown()).toContain('viento 10 km/h del S · a ~1.500 m 30 km/h del E')
    act(() => setCursor({ lng: 0, lat: 40.5 }))
    expect(page.querySelector('.cursor-wind')).toBeNull()
  })
})
