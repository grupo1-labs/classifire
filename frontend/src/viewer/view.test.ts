import { describe, expect, it } from 'vitest'

import { fitView } from './view'

/** Dónde cae en la pantalla un punto de la imagen con la vista dada (la ortográfica, con el eje y hacia abajo). */
function onScreen(view: ReturnType<typeof fitView>, [x, y]: [number, number], width: number, height: number) {
  const scale = 2 ** view.zoom
  return [width / 2 + (x - view.target[0]) * scale, height / 2 + (y - view.target[1]) * scale]
}

describe('la imagen encajada en el visor', () => {
  it('sin margen, centrada y entera, con un 5 % de aire', () => {
    const view = fitView({ width: 1000, height: 500 }, 1000, 500)
    expect(onScreen(view, [500, 250], 1000, 500)).toEqual([500, 250])
    expect(2 ** view.zoom).toBeCloseTo(0.95)
  })

  it('con la interfaz encima, en medio de lo que queda libre y sin meterse debajo', () => {
    const margin = { top: 122, right: 388, bottom: 76, left: 56 }
    const view = fitView({ width: 1000, height: 500 }, 1600, 900, margin)
    // El centro de la imagen, en el centro del área libre: (56 + 1156 / 2, 122 + 702 / 2).
    const [cx, cy] = onScreen(view, [500, 250], 1600, 900)
    expect(cx).toBeCloseTo(634)
    expect(cy).toBeCloseTo(473)
    // Las esquinas, dentro del área libre.
    const [x0, y0] = onScreen(view, [0, 0], 1600, 900)
    const [x1, y1] = onScreen(view, [1000, 500], 1600, 900)
    expect(x0).toBeGreaterThanOrEqual(56)
    expect(x1).toBeLessThanOrEqual(1600 - 388)
    expect(y0).toBeGreaterThanOrEqual(122)
    expect(y1).toBeLessThanOrEqual(900 - 76)
  })
})
