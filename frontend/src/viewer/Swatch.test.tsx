// @vitest-environment jsdom
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { LayerSwatch, Swatch } from './Swatch'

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

/** Cada marca de la muestra: su nombre, su relleno y su línea, como los pinta el navegador. */
function marks() {
  return [...page.querySelectorAll<HTMLElement>('[data-swatch-mark]')].map((mark) => ({
    title: mark.title,
    fill: mark.style.backgroundImage.startsWith('repeating-linear-gradient')
      ? 'hatch'
      : mark.style.backgroundColor
        ? 'solid'
        : 'none',
    line: mark.style.borderStyle || 'none',
  }))
}

describe('la muestra de una capa', () => {
  it('el fuego activo enseña sus tres niveles: alto relleno, medio rayado con línea y bajo solo la línea punteada', () => {
    act(() => root.render(<LayerSwatch kind="active_fire" />))
    expect(marks()).toEqual([
      { title: 'alto', fill: 'solid', line: 'none' },
      { title: 'medio', fill: 'hatch', line: 'solid' },
      { title: 'bajo', fill: 'none', line: 'dashed' },
    ])
  })

  it('el área quemada, probable rellena y posible rayada, las dos con la línea de su perímetro', () => {
    act(() => root.render(<LayerSwatch kind="burned_area" />))
    expect(marks()).toEqual([
      { title: 'probable', fill: 'solid', line: 'solid' },
      { title: 'posible', fill: 'hatch', line: 'solid' },
    ])
  })

  it('el humo es la zona potencialmente oculta: rayada en el otro sentido que los niveles medios, con su línea', () => {
    act(() => root.render(<LayerSwatch kind="smoke" />))
    expect(marks()).toEqual([{ title: 'zona potencialmente oculta', fill: 'hatch', line: 'solid' }])
    const smoke = page.querySelector<HTMLElement>('[data-swatch-mark]')!.style.backgroundImage
    act(() => root.render(<LayerSwatch kind="active_fire" />))
    const fire = page.querySelectorAll<HTMLElement>('[data-swatch-mark]')[1]!.style.backgroundImage
    expect(smoke).toMatch(/^repeating-linear-gradient\(-45deg/)
    expect(fire).toMatch(/^repeating-linear-gradient\(45deg/)
  })

  it('una capa de líneas, como EMS, sin relleno', () => {
    act(() => root.render(<Swatch color={[0, 220, 255]} fill="none" line="solid" title="Copernicus EMS" />))
    expect(marks()).toEqual([{ title: 'Copernicus EMS', fill: 'none', line: 'solid' }])
  })
})
