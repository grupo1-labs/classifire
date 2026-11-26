// @vitest-environment jsdom
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { ZoneCamera, ZoneCameraState } from '@/map/camera'
import type { FireZone } from '@/map/zones'
import { makeAnalysis } from '@/viewer/fixtures'

import { Inspector } from './Inspector'

const ZONE: FireZone = {
  name: 'Principal',
  namedAfter: 'Piedralaves',
  center: [-4.69, 40.31],
  box: [-4.8, 40.2, -4.5, 40.4],
  burned: { value: 8988, unit: 'ha', range: [8500, 9400], bound: null },
  fire: { value: 120, unit: 'ha', range: [90, 150], bound: null },
  nearbyCount: 12,
}

/** La cámara de las zonas, con el estado que se le dé: dice qué le piden. */
function camera(motion: ZoneCameraState['motion'], reduced = false) {
  const state: ZoneCameraState = { zone: ZONE, motion }
  return {
    subscribe: () => () => {},
    getState: () => state,
    orbit: vi.fn(),
    stop: vi.fn(),
    reducedMotion: () => reduced,
  }
}

let root: Root
let page: HTMLElement

function show(cam: ReturnType<typeof camera>) {
  act(() =>
    root.render(
      <Inspector
        analysis={makeAnalysis()}
        zones={[ZONE]}
        underSmoke={[]}
        selection={{ kind: 'zone', index: 0 }}
        camera={cam as unknown as ZoneCamera}
        onCenter={() => {}}
        onClose={() => {}}
        onNotice={() => {}}
      />,
    ),
  )
}

const button = (text: string) => [...page.querySelectorAll('button')].find((b) => b.textContent === text)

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

describe('la ficha de una zona del incendio', () => {
  it('sus cifras con su horquilla, sus núcleos y su centro en MGRS', () => {
    show(camera('still'))
    const text = page.textContent ?? ''
    expect(text).toContain('Zona principal')
    expect(text).toContain('junto a Piedralaves')
    expect(text).toContain('8.988 ha (8.500–9.400)')
    expect(text).toContain('12 a ≤ 10 km de su frente')
    expect(text).toMatch(/30T \w\w \d{4} \d{4}/)
  })

  it('quieta, «Orbitar» la orbita; orbitando, «Detener la órbita» la para', () => {
    const still = camera('still')
    show(still)
    act(() => button('Orbitar')!.click())
    expect(still.orbit).toHaveBeenCalledOnce()

    const orbiting = camera('orbiting')
    show(orbiting)
    act(() => button('Detener la órbita')!.click())
    expect(orbiting.stop).toHaveBeenCalledOnce()
  })

  it('con movimiento reducido no orbita, y lo dice', () => {
    show(camera('still', true))
    expect(button('Orbitar')).toBeUndefined()
    expect(page.textContent).toContain('Sin órbita: movimiento reducido')
  })
})
