// @vitest-environment jsdom
import { act, useState } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { Analysis } from '@/api/types'
import { makeAnalysis } from '@/viewer/fixtures'

import { type Background, type BackgroundOption, backgroundOptions, defaultBackground } from './basemap'
import { BasemapPicker } from './BasemapPicker'

let root: Root
let page: HTMLElement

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

type MapImage = NonNullable<Analysis['map_images']>['true_color']

const image = (path: string): MapImage => ({
  path,
  corners_lonlat: [
    [-4, 40],
    [-3.9, 40],
    [-3.9, 39.9],
    [-4, 39.9],
  ],
})
/** Un análisis con las imágenes del mapa: la True Color, la SWIR y, si se pide, la imagen sin humo. */
const withImages = (smokeFree = true): Analysis => ({
  ...makeAnalysis(),
  map_images: {
    true_color: image('map_true_color.webp'),
    swir: image('map_swir.webp'),
    previous_true_color: null,
    smoke_free: smokeFree ? image('map_smoke_free.webp') : null,
  },
})
const URL_ = '/results/avila-madrid-2026-07-26/analysis.json'
const ORTHO = 'data:image/webp;base64,AAAA'

describe('las opciones de fondo', () => {
  it('la ortofoto, la imagen sin humo y la True Color y la SWIR del reto, con su miniatura', () => {
    expect(backgroundOptions(withImages(), URL_, ORTHO)).toEqual([
      { id: 'orthophoto', thumbnail: ORTHO },
      { id: 'smoke_free', thumbnail: '/results/avila-madrid-2026-07-26/map_smoke_free.webp' },
      { id: 'true_color', thumbnail: '/results/avila-madrid-2026-07-26/map_true_color.webp' },
      { id: 'swir', thumbnail: '/results/avila-madrid-2026-07-26/map_swir.webp' },
    ])
  })

  it('por defecto, la ortofoto, también mientras se busca; sin ella, la True Color del reto', () => {
    expect(defaultBackground(backgroundOptions(withImages(), URL_, ORTHO))).toBe('orthophoto')
    // Mientras se busca (undefined), la ortofoto está, sin miniatura aún.
    const searching = backgroundOptions(withImages(), URL_, undefined)
    expect(searching[0]).toEqual({ id: 'orthophoto', thumbnail: null })
    expect(defaultBackground(searching)).toBe('orthophoto')
    // Sin ortofoto (null): sin conexión ni PMTiles de la zona.
    const without = backgroundOptions(withImages(), URL_, null)
    expect(without.map((o) => o.id)).toEqual(['smoke_free', 'true_color', 'swir'])
    expect(defaultBackground(without)).toBe('true_color')
  })

  it('lo que el análisis no trae no sale: sin imagen sin humo, ni ella; sin imágenes del mapa, solo la ortofoto', () => {
    expect(backgroundOptions(withImages(false), URL_, ORTHO).map((o) => o.id)).toEqual([
      'orthophoto',
      'true_color',
      'swir',
    ])
    expect(backgroundOptions(makeAnalysis(), URL_, ORTHO).map((o) => o.id)).toEqual(['orthophoto'])
    expect(defaultBackground(backgroundOptions(makeAnalysis(), URL_, null))).toBeNull()
  })
})

/** El selector, con su estado, como en el mapa. */
function Picker({ options }: { options: BackgroundOption[] }) {
  const [chosen, setChosen] = useState<Background>('orthophoto')
  return <BasemapPicker options={options} chosen={chosen} onChoose={setChosen} />
}

const fondo = () => page.querySelector<HTMLButtonElement>('button[aria-controls]')!
const minis = () =>
  [...page.querySelectorAll<HTMLButtonElement>('[role="listbox"] [role="option"]')].map((b) => ({
    text: b.textContent,
    selected: b.getAttribute('aria-selected'),
  }))

describe('el selector de fondo', () => {
  it('«Fondo», abajo a la derecha, enseña la miniatura y el nombre del fondo puesto; al pulsarlo, todas', () => {
    act(() => root.render(<Picker options={backgroundOptions(withImages(), URL_, ORTHO)} />))
    expect(fondo().textContent).toBe('Ortofoto')
    expect(fondo().style.backgroundImage).toBe(`url("${ORTHO}")`)
    expect(minis()).toEqual([])

    act(() => fondo().click())

    expect(minis()).toEqual([
      { text: 'Ortofotopara orientarse; otro sensor y otra fecha', selected: 'true' },
      { text: 'Sin humoreconstruida desde el SWIR: no es una foto', selected: 'false' },
      { text: 'True Colortal cual, con el humo', selected: 'false' },
      { text: 'SWIRatraviesa el humo', selected: 'false' },
    ])
  })

  it('elegir una miniatura la pone de fondo y cierra; pulsar fuera también cierra', () => {
    act(() => root.render(<Picker options={backgroundOptions(withImages(), URL_, ORTHO)} />))
    act(() => fondo().click())
    act(() => page.querySelectorAll<HTMLButtonElement>('[role="option"]')[1]!.click())

    expect(minis()).toEqual([])
    expect(fondo().textContent).toBe('Sin humo')

    act(() => fondo().click())
    act(() => document.body.dispatchEvent(new MouseEvent('pointerdown', { bubbles: true })))
    expect(minis()).toEqual([])
  })
})
