// @vitest-environment jsdom
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { Analysis } from '@/api/types'
import { makeAnalysis } from '@/viewer/fixtures'

import { acknowledgeCamera, CAMERA_MESSAGE, type MapCamera } from './cameraMessage'
import { type MapViewControl, ViewTabs } from './ViewTabs'

const plain = makeAnalysis()
/** El mismo análisis después de situarlo en el mapa: con georreferencia. */
const located: Analysis = {
  ...plain,
  georeference: {
    source: 'registration',
    crs: 'EPSG:32630',
    transform: [20, 0, 380000, 0, -20, 4480000],
    corners_lonlat: [
      [-4.4, 40.5],
      [-4.3, 40.5],
      [-4.3, 40.4],
      [-4.4, 40.4],
    ],
    residual_m: 8,
    inliers: 120,
    reference_scene: 'Sierra Oeste',
  },
}

let root: Root
let page: HTMLElement

function show(analysis: Analysis) {
  act(() => root.render(<ViewTabs analysis={analysis} image={<p>visor</p>} map={<p>mapa</p>} />))
}

const tabs = () => [...page.querySelectorAll('[role="tab"]')].map((t) => t.textContent)
/** Lo que se ve: el mapa o el visor. */
const shown = () => [...page.querySelectorAll('[role="region"]')]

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

describe('el mapa o el visor', () => {
  it('sin georreferencia, el visor, y nada en la cabecera', () => {
    show(plain)
    expect(tabs()).toEqual([])
    expect(page.querySelectorAll('button')).toHaveLength(0)
    expect(shown().map((p) => p.textContent)).toEqual(['visor'])
  })

  it('situado en el mapa, solo el mapa: las imágenes se ven en Fondo y con Comparar, sin la pestaña «Visor»', () => {
    show(located)
    expect(tabs()).toEqual([])
    expect(shown().map((p) => p.textContent)).toEqual(['mapa'])
    expect(page.textContent).not.toContain('visor')
  })

  it('si la georreferencia llega después, pasa al mapa', () => {
    show(plain)
    show(located)
    expect(shown().map((p) => p.textContent)).toEqual(['mapa'])
  })

  it('si la georreferencia se va (al rehacer un análisis a medias), vuelve el visor', () => {
    show(located)
    show(plain)
    expect(shown().map((p) => p.textContent)).toEqual(['visor'])
  })
})

describe('la cámara que manda la presentación', () => {
  /** Un mensaje de cámara del marco padre del mismo origen; devuelve la cámara que queda pedida. */
  function sendCamera(): MapCamera {
    const camera = { type: CAMERA_MESSAGE, center: [-4.4, 40.36], zoom: 11.3, pitch: 62, bearing: -20 }
    act(() => window.dispatchEvent(new MessageEvent('message', { data: camera, origin: location.origin, source: window })))
    return { center: [-4.4, 40.36], zoom: 11.3, pitch: 62, bearing: -20 }
  }

  it('con el mapa, el mapa la pone', () => {
    show(located)
    const camera = sendCamera()
    expect(shown().map((p) => p.textContent)).toEqual(['mapa'])
    act(() => acknowledgeCamera(camera))
  })

  it('sin georreferencia, el mapa la pone en cuanto llega', () => {
    show(plain)
    const camera = sendCamera()
    expect(shown().map((p) => p.textContent)).toEqual(['visor'])
    show(located)
    expect(shown().map((p) => p.textContent)).toEqual(['mapa'])
    act(() => acknowledgeCamera(camera))
  })
})

describe('2D | 3D, en la cabecera', () => {
  let header: HTMLElement

  beforeEach(() => {
    header = document.body.appendChild(document.createElement('div'))
  })

  afterEach(() => {
    act(() => root.render(<p />))
    header.remove()
  })

  /** Lo que dice el mapa de su vista: en 2D y con relieve, si no se cambia. */
  function mapView(view: Partial<MapViewControl> = {}): MapViewControl {
    return { terrainView: false, no3dReason: null, to2d: vi.fn(), to3d: vi.fn(), ...view }
  }

  function showInHeader(analysis: Analysis, view: MapViewControl | null) {
    act(() =>
      root.render(
        <ViewTabs analysis={analysis} image={<p>visor</p>} map={<p>mapa</p>} tabsTarget={header} viewControl={view} />,
      ),
    )
  }

  const button = (name: string) =>
    [...header.querySelectorAll('button')].find((b) => b.textContent === name) as HTMLButtonElement

  it('van en la cabecera, solos, y cambian la vista del mapa', () => {
    const view = mapView()
    showInHeader(located, view)
    expect([...header.querySelectorAll('button')].map((b) => b.textContent)).toEqual(['2D', '3D'])
    expect(button('2D').getAttribute('aria-pressed')).toBe('true')
    expect(button('3D').getAttribute('aria-pressed')).toBe('false')

    act(() => button('3D').click())
    expect(view.to3d).toHaveBeenCalledTimes(1)
    act(() => button('2D').click())
    expect(view.to2d).toHaveBeenCalledTimes(1)
  })

  it('sin el mapa no se pueden pulsar: sin georreferencia no salen, y con ella, apagados hasta que el mapa dice su vista', () => {
    showInHeader(plain, null)
    expect(header.querySelectorAll('button')).toHaveLength(0)

    showInHeader(located, null)
    expect(button('2D').disabled).toBe(true)
    expect(button('3D').disabled).toBe(true)
    expect(button('2D').getAttribute('aria-pressed')).toBe('true')
  })

  it('el pulsado es la vista que dice el mapa: también si la inclina otro (el ratón, una zona)', () => {
    showInHeader(located, mapView({ terrainView: true }))
    expect(button('3D').getAttribute('aria-pressed')).toBe('true')
    expect(button('2D').getAttribute('aria-pressed')).toBe('false')
  })

  it('sin relieve, 3D sale apagado y dice por qué; 2D se puede pulsar', () => {
    showInHeader(located, mapView({ no3dReason: 'Buscando el relieve…' }))
    expect(button('3D').disabled).toBe(true)
    expect(button('3D').title).toBe('Buscando el relieve…')
    expect(button('2D').disabled).toBe(false)
  })
})

it('con `tabsTarget`, 2D | 3D se pintan allí (la cabecera) y el mapa, en su sitio', () => {
  const header = document.body.appendChild(document.createElement('div'))
  act(() =>
    root.render(<ViewTabs analysis={located} image={<p>visor</p>} map={<p>mapa</p>} tabsTarget={header} />),
  )
  expect(header.querySelectorAll('button')).toHaveLength(2)
  expect(page.querySelectorAll('button')).toHaveLength(0)
  expect(shown().map((p) => p.textContent)).toEqual(['mapa'])
  act(() => root.render(<p />))
  header.remove()
})
