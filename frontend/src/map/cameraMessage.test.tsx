// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { acknowledgeCamera, CAMERA_MESSAGE, CAMERA_READY_MESSAGE, readCamera, useRequestedCamera } from './cameraMessage'

/** La cámara del final de la transición de la presentación, en la Sierra Oeste. */
const CAMERA = { center: [-4.4, 40.36], zoom: 11.3, pitch: 62, bearing: -20 }

/** Un mensaje como lo recibe la app: de `source` (por defecto, el marco padre, que en una página sola es ella misma) y
 *  con el origen `origin`. */
function receive(data: unknown, { origin = location.origin, source = window as MessageEventSource | null } = {}) {
  act(() => window.dispatchEvent(new MessageEvent('message', { data, origin, source })))
}

/** Lo que da `useRequestedCamera` en un componente montado. */
function watch() {
  const seen: unknown[] = []
  function Probe() {
    seen.push(useRequestedCamera())
    return null
  }
  const page = document.body.appendChild(document.createElement('div'))
  const root = createRoot(page)
  act(() => root.render(<Probe />))
  return {
    latest: () => seen.at(-1),
    close: () => {
      act(() => root.unmount())
      page.remove()
    },
  }
}

beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('la cámara que manda la presentación', () => {
  it('lee el centro, el zoom, la inclinación y el rumbo', () => {
    expect(readCamera({ type: CAMERA_MESSAGE, ...CAMERA })).toEqual(CAMERA)
  })

  it.each([
    ['otro tipo de mensaje', { type: 'otra-cosa', ...CAMERA }],
    ['sin centro', { type: CAMERA_MESSAGE, zoom: 11, pitch: 60, bearing: 0 }],
    ['un centro de tres números', { type: CAMERA_MESSAGE, ...CAMERA, center: [-4.4, 40.36, 0] }],
    ['un zoom que no es un número', { type: CAMERA_MESSAGE, ...CAMERA, zoom: '11' }],
    ['una inclinación infinita', { type: CAMERA_MESSAGE, ...CAMERA, pitch: Infinity }],
    ['una latitud fuera del mapa', { type: CAMERA_MESSAGE, ...CAMERA, center: [-4.4, 91] }],
    ['sin rumbo', { type: CAMERA_MESSAGE, center: [-4.4, 40.36], zoom: 11, pitch: 60 }],
    ['algo que no es un objeto', 'wildfire:camera'],
  ])('no acepta %s', (_case, data) => {
    expect(readCamera(data)).toBeNull()
  })

  it('la del marco padre del mismo origen queda pedida hasta que el mapa la pone, y entonces se le avisa', () => {
    const post = vi.spyOn(window, 'postMessage')
    const probe = watch()
    receive({ type: CAMERA_MESSAGE, ...CAMERA })
    const camera = probe.latest()
    expect(camera).toEqual(CAMERA)

    act(() => acknowledgeCamera(camera as never))
    expect(probe.latest()).toBeNull()
    expect(post).toHaveBeenCalledWith({ type: CAMERA_READY_MESSAGE }, location.origin)
    probe.close()
    post.mockRestore()
  })

  it.each([
    ['de otro origen', { origin: 'https://otra.example' }],
    ['de otra ventana', { source: null }],
  ])('no hace caso a una %s', (_case, from) => {
    const probe = watch()
    receive({ type: CAMERA_MESSAGE, ...CAMERA }, from)
    expect(probe.latest()).toBeNull()
    probe.close()
  })
})
