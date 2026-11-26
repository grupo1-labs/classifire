// @vitest-environment jsdom
import { act, type Ref } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { Analysis, Feature, FirePerimeter, Layer, Measure, SmokeDirection } from '@/api/types'

import { makeAnalysis, makeContextLayer, makeLayer } from './fixtures'
import type { Zone } from './layers'
import { fitView } from './view'
import { Viewer } from './Viewer'

/** Lo que el visor le da a deck.gl y lo que deck.gl le devuelve. */
interface DeckProps {
  viewState: { target: number[]; zoom: number; maxZoom: number }
  controller: { maxBounds: [[number, number], [number, number]] }
  layers: { id: string; props: Record<string, unknown> }[]
  onViewStateChange: (change: { viewState: object; interactionState: object }) => void
  onHover: (info: { x: number; y: number; picked: boolean }) => void
  onClick: (info: { x: number; y: number; picked: boolean }) => void
}

/** La de jsdom no existe: el visor pone el relleno del área quemada en una `ImageData`. */
class FakeImageData {
  data: Uint8ClampedArray
  width: number
  height: number
  constructor(data: Uint8ClampedArray, width: number, height: number) {
    this.data = data
    this.width = width
    this.height = height
  }
}

// deck.gl pinta con WebGL, que jsdom no tiene. Este guarda lo que recibe; lo que hay bajo el puntero lo pone la prueba.
const deck = vi.hoisted(() => ({
  props: {} as DeckProps,
  underPointer: [] as { object: unknown; sourceLayer: { id: string } }[],
}))
vi.mock('@deck.gl/react', async () => {
  const { useImperativeHandle } = await import('react')
  return {
    default: function DeckGL({ ref, ...props }: DeckProps & { ref: Ref<unknown> }) {
      useImperativeHandle(ref, () => ({ pickMultipleObjects: () => deck.underPointer }))
      deck.props = props
      return null
    },
  }
})

/** jsdom no maqueta: el tamaño del visor lo dice la prueba, por el ResizeObserver con el que lo mide. */
let observed: { callback: ResizeObserverCallback; target: Element }[] = []
class FakeResizeObserver {
  callback: ResizeObserverCallback
  constructor(callback: ResizeObserverCallback) {
    this.callback = callback
  }
  observe(target: Element) {
    observed.push({ callback: this.callback, target })
  }
  unobserve() {}
  disconnect() {}
}

function resize(width: number, height: number) {
  const box = { contentRect: { width, height }, borderBoxSize: [{ inlineSize: width, blockSize: height }] }
  act(() => {
    for (const { callback, target } of observed) {
      callback([{ ...box, target } as unknown as ResizeObserverEntry], {} as ResizeObserver)
    }
  })
}

const ha: Measure = { value: 1, unit: 'ha', range: null, bound: null }
/** El perímetro del incendio, en píxeles: un anillo de fuera y un hueco. */
const OUTER: [number, number][] = [
  [0, 0],
  [8, 0],
  [8, 6],
  [0, 6],
  [0, 0],
]
const HOLE: [number, number][] = [
  [2, 2],
  [3, 2],
  [3, 3],
  [2, 3],
  [2, 2],
]
const firePerimeter: FirePerimeter = {
  pixel: { type: 'MultiPolygon', coordinates: [[OUTER, HOLE]] },
  lonlat: null,
  length: { ...ha, unit: 'px' },
  parts: 1,
  outside: ha,
  method: 'prueba',
}
const burned: Layer = { ...makeLayer('burned_area', ['high', 'nominal']), fire_perimeter: firePerimeter }

const analysis: Analysis = {
  ...makeAnalysis([burned, makeLayer('active_fire', ['high', 'nominal']), makeLayer('smoke', ['nominal'])]),
  grid: { width: 3864, height: 2564 },
}

let root: Root
let page: HTMLElement

/** El visor con el análisis, en un hueco de 1000 × 500 px, con el relleno del área quemada ya pintado. */
async function show(shown: Analysis = analysis) {
  act(() => root.render(<Viewer analysis={shown} url="/results/a/analysis.json" />))
  resize(1000, 500)
  await act(async () => {})
}

/** La capa de deck.gl con ese id, la que se dibuja. */
function layer(id: string) {
  const found = deck.props.layers.find((l) => l.id === id)
  if (!found) throw new Error(`Sin la capa ${id}: ${deck.props.layers.map((l) => l.id).join(', ')}`)
  return found.props
}
const ids = () => deck.props.layers.map((l) => l.id)

/** Marca o desmarca una casilla de «Capas», abriéndolo si hace falta. */
function click(text: string) {
  const capas = [...page.querySelectorAll('button')].find((b) => b.textContent === 'Capas ▾')!
  if (capas.getAttribute('aria-expanded') !== 'true') act(() => capas.click())
  const label = [...page.querySelectorAll('label')].find((l) => l.textContent?.startsWith(text))!
  act(() => label.querySelector('input')!.click())
}
/** Las casillas de «Capas», con si están marcadas. */
function checkboxes() {
  const capas = [...page.querySelectorAll('button')].find((b) => b.textContent === 'Capas ▾')!
  if (capas.getAttribute('aria-expanded') !== 'true') act(() => capas.click())
  return [...page.querySelectorAll('label')]
    .filter((l) => l.querySelector('input[type="checkbox"]'))
    .map((l) => [l.textContent, l.querySelector('input')!.checked])
}

/** La vista que el visor le pide a deck.gl. */
function shownView() {
  const { target, zoom } = deck.props.viewState
  return { target, zoom }
}

beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('ResizeObserver', FakeResizeObserver)
  vi.stubGlobal('ImageData', FakeImageData)
  observed = []
  deck.underPointer = []
  page = document.body.appendChild(document.createElement('div'))
  root = createRoot(page)
})

afterEach(() => {
  act(() => root.unmount())
  page.remove()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('el área quemada, como en el mapa', () => {
  it('su relleno, en una imagen con la opacidad del relleno, y encima la línea del perímetro del incendio con su halo', async () => {
    await show()
    const fill = layer('burned-area-fill')
    // La imagen del análisis entera, a la mitad (3864 px no caben en 2560), estirada sobre sus píxeles.
    expect(fill.image).toMatchObject({ width: 1932, height: 1282 })
    expect(fill.bounds).toEqual([0, 2564, 3864, 0])
    expect(fill.opacity).toBe(0.8)
    expect(layer('fire-perimeter').data).toEqual([OUTER, HOLE])
    expect(layer('fire-perimeter').getWidth).toBe(2.5)
    expect(layer('fire-perimeter-halo').data).toBe(layer('fire-perimeter').data)
    // Encima del relleno, y debajo del humo y del fuego.
    const order = [
      'burned-area-fill',
      'fire-perimeter-halo',
      'fire-perimeter',
      'smoke-test-nominal',
      'active_fire-test',
    ]
    expect(ids().filter((id) => order.includes(id))).toEqual(order)
  })

  it('sin los polígonos de sus zonas', async () => {
    await show()
    expect(ids().filter((id) => id.startsWith('burned_area'))).toEqual([])
  })
})

describe('«Capas ▾», como en el mapa de B', () => {
  it('las capas del análisis, con los valores por defecto y los textos del mapa: el perímetro aparte, sin las zonas que se salvaron ni los niveles', async () => {
    await show()
    // Sin núcleos, carreteras, viento, anillos ni cuadrícula: van en lon/lat, en el mapa.
    expect(checkboxes()).toEqual([
      ['Perímetro del incendio', true],
      ['Área quemada', true],
      ['Zonas que se salvarondentro del perímetro', false],
      ['Fuego activo', true],
      ['Humo', true],
      ['Niveles de confianza', false],
    ])
  })

  it('apagar el área quemada esconde su relleno y deja la línea del perímetro, que se apaga aparte', async () => {
    await show()
    const visible = (id: string) => layer(id).visible
    click('Área quemada')
    expect(['burned-area-fill', 'fire-perimeter-halo', 'fire-perimeter'].map(visible)).toEqual([false, true, true])
    click('Perímetro del incendio')
    expect(['fire-perimeter-halo', 'fire-perimeter'].map(visible)).toEqual([false, false])
  })

  it('«Niveles de confianza» enseña la línea discontinua del nivel probable y el fuego con la trama de cada nivel', async () => {
    await show()
    expect(layer('burned-area-levels')).toMatchObject({ visible: false, data: [] })
    expect(ids()).toContain('active_fire-test') // el fuego de un solo trazo
    click('Niveles de confianza')
    const high = burned.contours!.pixel.features.find((f) => f.properties.level === 'high')!
    expect(layer('burned-area-levels')).toMatchObject({ visible: true, data: high.geometry.coordinates.flat() })
    expect(ids()).toEqual(expect.arrayContaining(['active_fire-test-nominal', 'active_fire-test-high']))
    expect(ids()).not.toContain('active_fire-test')
  })

  it('el umbral «Probable + posible» quita los trozos sueltos del área quemada, con su línea punteada', async () => {
    const loose: Layer = { ...makeLayer('burned_area', ['high', 'low']), fire_perimeter: firePerimeter }
    await show({ ...analysis, layers: [loose] })
    expect(layer('burned-area-loose-pieces').visible).toBe(true)
    // Como en el mapa, el umbral sale con «Niveles de confianza».
    click('Niveles de confianza')
    const step = [...page.querySelectorAll('button')].find((b) => b.textContent === 'Probable + posible')!
    act(() => step.click())
    expect(layer('burned-area-loose-pieces').visible).toBe(false)
  })

  it('la opacidad del relleno apaga el relleno, no la línea', async () => {
    await show()
    const capas = [...page.querySelectorAll('button')].find((b) => b.textContent === 'Capas ▾')!
    act(() => capas.click())
    const range = page.querySelector<HTMLInputElement>('input[aria-label="Opacidad del relleno"]')!
    act(() => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(range, '0.3')
      range.dispatchEvent(new Event('input', { bubbles: true }))
    })
    expect(layer('burned-area-fill').opacity).toBe(0.3)
    expect(layer('fire-perimeter').opacity ?? 1).toBe(1)
  })
})

describe('la leyenda, como en el mapa de B', () => {
  const legend = () => [...page.querySelectorAll('[aria-label="Leyenda"] li')].map((li) => li.textContent)
  const withSmoke: Analysis = {
    ...analysis,
    smoke_direction: { toward_deg: 46.4, uncertainty_deg: 30, reference: 'image', plumes: [] },
  }

  it('enseña solo lo encendido, con los textos del mapa: el humo, hacia su rumbo, y sin el fondo, que dice «Fondo»', async () => {
    await show(withSmoke)
    expect(legend()).toEqual([
      'Perímetro del incendio',
      'Área quemada · probable | posible',
      'Fuego activo',
      'Humo · hacia NE',
    ])
    click('Zonas que se salvaron')
    expect(legend()).toContain('Zonas que se salvaron')
    click('Humo')
    expect(legend()).not.toContain('Humo · hacia NE')
  })

  it('la dirección del humo ya no va en un recuadro aparte', async () => {
    await show(withSmoke)
    expect(page.textContent).not.toContain('Dirección del humo')
  })

  it('sobre la imagen, una flecha por pluma, que se apaga con el humo', async () => {
    const plume = { toward_deg: 46.4, uncertainty_deg: 30, source_px: [5, 4], smoke_px: [7, 2] }
    await show({ ...withSmoke, smoke_direction: { ...withSmoke.smoke_direction!, plumes: [plume] } as SmokeDirection })
    expect(ids()).toContain('smoke-direction')
    click('Humo')
    expect(ids()).not.toContain('smoke-direction')
  })
})

describe('la vista', () => {
  it('sin tocarla, se vuelve a encajar al cambiar el tamaño, aunque deck.gl la ajuste a sus bordes', async () => {
    await show()
    // Al montar y al cambiar de tamaño, deck.gl ajusta la vista a `maxBounds` y avisa, sin que nadie la toque.
    const { viewState } = deck.props
    const adjusted = { ...viewState, zoom: viewState.zoom - 1e-9 }
    act(() => deck.props.onViewStateChange({ viewState: adjusted, interactionState: {} }))
    resize(600, 400)
    expect(shownView()).toEqual(fitView(analysis.grid, 600, 400))
  })

  /** El botón con esa etiqueta. */
  const press = (label: string) =>
    act(() => page.querySelector<HTMLButtonElement>(`button[aria-label="${label}"]`)!.click())

  it('⌂ vuelve a la imagen entera después de acercarse', async () => {
    await show()
    act(() =>
      deck.props.onViewStateChange({
        viewState: { target: [100, 100, 0], zoom: 3 },
        interactionState: { isZooming: true },
      }),
    )
    expect(shownView()).toEqual({ target: [100, 100, 0], zoom: 3 })
    press('Ver la imagen entera')
    expect(shownView()).toEqual(fitView(analysis.grid, 1000, 500))
  })

  it('+ y − acercan y alejan un nivel, sin pasar de 16 px por píxel ni alejarse más que la imagen entera', async () => {
    await show()
    const fit = fitView(analysis.grid, 1000, 500)
    press('Acercar')
    expect(shownView()).toEqual({ ...fit, zoom: fit.zoom + 1 })
    for (let i = 0; i < 10; i++) press('Acercar')
    expect(shownView().zoom).toBe(4)
    for (let i = 0; i < 10; i++) press('Alejar')
    expect(shownView()).toEqual(fit)
  })

  it('al alejarse cerca de un borde, la imagen no se sale de la vista', async () => {
    await show()
    const fit = fitView(analysis.grid, 1000, 500)
    // De cerca, en la esquina de arriba a la izquierda: al alejarse un nivel, el centro se aparta del borde.
    const [[x0, y0]] = deck.props.controller.maxBounds
    const near = 2 ** (fit.zoom + 3)
    act(() =>
      deck.props.onViewStateChange({
        viewState: { target: [x0 + 500 / near, y0 + 250 / near, 0], zoom: fit.zoom + 3 },
        interactionState: { isZooming: true },
      }),
    )
    press('Alejar')
    const { target, zoom } = shownView()
    expect(zoom).toBeCloseTo(fit.zoom + 2)
    expect(target[0]! - 500 / 2 ** zoom).toBeCloseTo(x0)
    expect(target[1]! - 250 / 2 ** zoom).toBeCloseTo(y0)
  })

  it('se acerca hasta 16 px por píxel, y no se aleja ni se sale de la imagen entera encajada', async () => {
    await show()
    const { viewState, controller } = deck.props
    expect(viewState.maxZoom).toBe(4)
    const [[x0, y0], [x1, y1]] = controller.maxBounds
    expect((x0 + x1) / 2).toBeCloseTo(3864 / 2)
    expect((y0 + y1) / 2).toBeCloseTo(2564 / 2)
    expect((x1 - x0) * 2 ** viewState.zoom).toBeCloseTo(1000)
    expect((y1 - y0) * 2 ** viewState.zoom).toBeCloseTo(500)
  })

  it('una imagen diminuta se encaja en el zoom máximo, centrada y sin poder moverse', async () => {
    await show({ ...analysis, grid: { width: 10, height: 8 } })
    const { viewState, controller } = deck.props
    expect(viewState.zoom).toBe(viewState.maxZoom)
    const [[x0, y0], [x1, y1]] = controller.maxBounds
    expect((x0 + x1) / 2).toBeCloseTo(5)
    expect((y0 + y1) / 2).toBeCloseTo(4)
    expect((x1 - x0) * 2 ** viewState.zoom).toBeCloseTo(1000)
    expect((y1 - y0) * 2 ** viewState.zoom).toBeCloseTo(500)
  })
})

describe('«Fondo», como en el mapa', () => {
  const picker = () => page.querySelector<HTMLButtonElement>('button[aria-label^="Fondo:"]')
  const legend = () => page.querySelector('[aria-label="Leyenda"] li:last-child')?.textContent

  it('abajo a la derecha, la True Color o la SWIR del reto, con su miniatura', async () => {
    await show()
    expect(picker()?.textContent).toBe('True Color')
    act(() => picker()!.click())
    const options = [...page.querySelectorAll('[role="option"]')]
    expect(options.map((o) => o.querySelector('b')?.textContent)).toEqual(['True Color', 'SWIR'])
    expect(options.map((o) => o.querySelector('img')?.getAttribute('src'))).toEqual([
      '/results/a/true_color.png',
      '/results/a/swir.png',
    ])
  })

  it('elegir la SWIR la pone debajo de las capas y lo dice «Fondo», no la leyenda (el mapa de B); «Comparar» la deja a la izquierda', async () => {
    await show()
    act(() => picker()!.click())
    const options = [...page.querySelectorAll<HTMLButtonElement>('[role="option"]')]
    const swir = options.find((o) => o.textContent?.startsWith('SWIR'))!
    act(() => swir.click())
    expect([layer('image-swir').visible, layer('image-true_color').visible]).toEqual([true, false])
    expect(picker()?.textContent).toBe('SWIR')
    expect(page.querySelector('[aria-label="Leyenda"]')?.textContent).not.toContain('Fondo')
    act(() => [...page.querySelectorAll('button')].find((b) => b.textContent === 'Comparar')!.click())
    expect(legend()).toBe('Fondo: SWIR | True Color')
    // Al comparar, «Fondo» no sale: lo dicen los selectores, como en la maqueta.
    expect(picker()).toBeNull()
  })
})

describe('«Comparar», como en la maqueta', () => {
  const button = () => [...page.querySelectorAll('button')].find((b) => b.textContent === 'Comparar')!
  const slider = () => page.querySelector<HTMLElement>('[role="slider"]')
  const select = (side: string) =>
    page.querySelector<HTMLSelectElement>(`select[aria-label="Imagen ${side} de la cortina"]`)
  /** Lo que se ve de cada imagen del reto: si se ve y dónde la recorta la cortina, en x de la imagen. */
  const image = (id: string) => {
    const { visible, clipBounds } = layer(`image-${id}`) as { visible: boolean; clipBounds: number[] }
    return visible ? [clipBounds[0]!, clipBounds[2]!].map((x) => Math.max(-1, Math.min(9999, x))) : 'oculta'
  }

  it('sin comparar, la True Color entera y sin cortina', async () => {
    await show()
    expect(button().getAttribute('aria-pressed')).toBe('false')
    expect(slider()).toBeNull()
    expect([image('true_color'), image('swir')]).toEqual([[-1, 9999], 'oculta'])
  })

  it('va junto a «Capas ▾» y pone la cortina, con su asa ◀▶ y un selector encima de cada lado: True Color | SWIR', async () => {
    await show()
    expect(button().previousElementSibling?.textContent).toContain('Capas ▾')
    act(() => button().click())
    expect(button().getAttribute('aria-pressed')).toBe('true')
    expect(slider()?.textContent).toBe('◀▶')
    expect([select('a la izquierda')?.value, select('a la derecha')?.value]).toEqual(['true_color', 'swir'])
    expect(select('a la izquierda')?.selectedOptions[0]?.textContent).toBe('◀ Imagen del reto · True Color')
    expect(select('a la derecha')?.selectedOptions[0]?.textContent).toBe('Imagen del reto · SWIR ▶')
    // La cortina, en medio de la vista: en el centro de la imagen (x = 1932).
    expect([image('true_color'), image('swir')]).toEqual([
      [-1, 1932],
      [1932, 9999],
    ])
  })

  it('al entrar apaga las capas y al salir vuelven las que había', async () => {
    await show()
    click('Niveles de confianza')
    act(() => button().click())
    expect(checkboxes().map(([, checked]) => checked)).toEqual([false, false, false, false, false, false])
    click('Fuego activo') // a mitad de comparar se puede encender una
    act(() => button().click())
    expect(checkboxes()).toEqual([
      ['Perímetro del incendio', true],
      ['Área quemada', true],
      ['Zonas que se salvarondentro del perímetro', false],
      ['Fuego activo', true],
      ['Humo', true],
      ['Niveles de confianza', true],
    ])
  })

  it('cada selector cambia la imagen de su lado, y la leyenda dice las dos', async () => {
    await show()
    act(() => button().click())
    const legend = () => page.querySelector('[aria-label="Leyenda"] li:last-child')?.textContent
    expect(legend()).toBe('Fondo: True Color | SWIR')
    act(() => {
      select('a la izquierda')!.value = 'swir'
      select('a la izquierda')!.dispatchEvent(new Event('change', { bubbles: true }))
    })
    // La SWIR a los dos lados: entera, y la True Color, oculta.
    expect([image('true_color'), image('swir')]).toEqual(['oculta', [-1, 9999]])
    expect(legend()).toBe('Fondo: SWIR | SWIR')
  })

  it('se arrastra por el asa, y un gesto cancelado la suelta: ya no sigue al ratón', async () => {
    await show()
    act(() => button().click())
    // jsdom no maqueta ni captura el puntero: la vista mide 1000 px desde x = 0.
    slider()!.setPointerCapture = () => {}
    page.querySelector<HTMLElement>('.viewer')!.getBoundingClientRect = () => ({ left: 0, width: 1000 }) as DOMRect
    const pointer = (type: string, clientX = 0) =>
      act(() => slider()!.dispatchEvent(new PointerEvent(type, { bubbles: true, clientX, pointerId: 1 })))
    pointer('pointerdown', 500)
    pointer('pointermove', 300)
    expect(slider()!.getAttribute('aria-valuenow')).toBe('30')
    pointer('pointercancel')
    pointer('pointermove', 700)
    expect(slider()!.getAttribute('aria-valuenow')).toBe('30')
  })

  it('la cortina recibe el foco, se mueve con las flechas y con Inicio y Fin, y dice cuánto se ve de cada imagen', async () => {
    await show()
    act(() => button().click())
    const press = (key: string) =>
      act(() => slider()!.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true })))
    const said = () => slider()!.getAttribute('aria-valuetext')
    expect(slider()!.tabIndex).toBe(0)
    expect(said()).toBe('50 % True Color, 50 % SWIR')
    press('ArrowLeft')
    expect(said()).toBe('45 % True Color, 55 % SWIR')
    press('ArrowUp')
    expect(said()).toBe('50 % True Color, 50 % SWIR')
    // Como en la maqueta, el asa no se sale de la vista: del 5 % al 95 %.
    press('Home')
    expect(said()).toBe('5 % True Color, 95 % SWIR')
    press('ArrowDown')
    expect(said()).toBe('5 % True Color, 95 % SWIR')
    press('End')
    expect(said()).toBe('95 % True Color, 5 % SWIR')
  })
})

describe('el tooltip', () => {
  const fire = (level: Zone['level'], reasons: Zone['reasons'] = []): Zone => ({
    polygon: [],
    kind: 'active_fire',
    level,
    reasons,
  })
  const smoke: Zone = { polygon: [], kind: 'smoke', level: 'nominal', reasons: [] }
  const possible: Zone = { polygon: [], kind: 'burned_area', level: 'nominal', reasons: ['gap_filled'] }
  /** Una zona bajo el puntero, por su cara o por su contorno. */
  const face = (zone: Zone) => ({ object: zone, sourceLayer: { id: `${zone.kind}-${zone.level}-fill` } })
  const outline = (zone: Zone) => ({ object: zone, sourceLayer: { id: `${zone.kind}-${zone.level}-stroke` } })

  /** El puntero se para en (x, y) y espera a que salga el tooltip; devuelve sus líneas. */
  function rest(x = 100, y = 100) {
    act(() => deck.props.onHover({ x, y, picked: true }))
    act(() => vi.advanceTimersByTime(200))
    return lines()
  }
  const lines = () =>
    [...(page.querySelector('[role="tooltip"]')?.children ?? [])].map((line) => line.textContent)

  beforeEach(async () => {
    vi.useFakeTimers()
    await show()
  })

  it('cuando el puntero se para, da las zonas bajo él de arriba abajo, también lo que hay bajo el humo', () => {
    deck.underPointer = [face(fire('high')), face(smoke), face(possible)]
    expect(rest()).toEqual([
      'Fuego activo · Alto',
      'Humo · Zona potencialmente oculta',
      'Área quemada · Posible\n· añadido al cerrar huecos pequeños (cierre de 40 m)',
    ])
  })

  it('de cada capa, solo las zonas con el puntero dentro: el contorno de una vecina no cuenta', () => {
    deck.underPointer = [face(fire('high')), outline(fire('nominal', ['growth_only'])), face(possible)]
    expect(rest()).toEqual([
      'Fuego activo · Alto',
      'Área quemada · Posible\n· añadido al cerrar huecos pequeños (cierre de 40 m)',
    ])
  })

  it('un trozo de fuego más pequeño que un píxel de pantalla se toca por su contorno', () => {
    deck.underPointer = [outline(fire('low', ['clipped'])), face(possible)]
    expect(rest()[0]).toBe(
      'Fuego activo · Bajo\n· B12 recortado a 255 en el render: solo sabemos que brillaba más que el tope',
    )
  })

  it('una línea por texto: dos trozos vecinos del mismo nivel y con los mismos motivos salen una vez', () => {
    deck.underPointer = [outline(fire('low', ['clipped'])), outline(fire('low', ['clipped']))]
    expect(rest()).toHaveLength(1)
  })

  describe('el área quemada, que va en una imagen', () => {
    /** Lo probable, de 8 × 6 px con un hueco; lo posible, a su derecha, añadido al cerrar huecos. */
    const zones: Feature[] = [
      {
        type: 'Feature',
        geometry: { type: 'MultiPolygon', coordinates: [[OUTER, HOLE]] },
        properties: { level: 'high', reasons: [] },
      },
      {
        type: 'Feature',
        geometry: { type: 'MultiPolygon', coordinates: [[OUTER.map(([x, y]) => [x + 8, y] as [number, number])]] },
        properties: { level: 'nominal', reasons: ['gap_filled'] },
      },
    ]
    const drawn: Analysis = {
      ...analysis,
      layers: [{ ...burned, contours: { pixel: { type: 'FeatureCollection', features: zones }, lonlat: null } }],
    }
    /** La vista con el punto (x, y) de la imagen en el centro de la pantalla, a 1 px de pantalla por píxel. */
    function lookAt(x: number, y: number) {
      act(() =>
        deck.props.onViewStateChange({
          viewState: { target: [x, y, 0], zoom: 0 },
          interactionState: { isZooming: true },
        }),
      )
    }

    beforeEach(async () => {
      await show(drawn)
    })

    it('sale en el tooltip, con su nivel y sus motivos, aunque deck.gl no toque nada', () => {
      lookAt(5, 4)
      act(() => deck.props.onHover({ x: 500, y: 250, picked: false }))
      act(() => vi.advanceTimersByTime(200))
      expect(lines()).toEqual(['Área quemada · Probable'])
      lookAt(12, 3)
      act(() => deck.props.onHover({ x: 500, y: 250, picked: false }))
      act(() => vi.advanceTimersByTime(200))
      expect(lines()).toEqual(['Área quemada · Posible\n· añadido al cerrar huecos pequeños (cierre de 40 m)'])
    })

    it('debajo del fuego y del humo, y no en sus huecos', () => {
      lookAt(5, 4)
      deck.underPointer = [face(fire('high')), face(smoke)]
      expect(rest(500, 250)).toEqual([
        'Fuego activo · Alto',
        'Humo · Zona potencialmente oculta',
        'Área quemada · Probable',
      ])
      deck.underPointer = []
      lookAt(2.5, 2.5)
      act(() => deck.props.onHover({ x: 500, y: 250, picked: false }))
      act(() => vi.advanceTimersByTime(200))
      expect(lines()).toEqual([])
    })

    it('apagada en «Capas», no sale', () => {
      lookAt(5, 4)
      click('Área quemada')
      act(() => deck.props.onHover({ x: 500, y: 250, picked: false }))
      act(() => vi.advanceTimersByTime(200))
      expect(lines()).toEqual([])
    })
  })

  it('se va al volver a la imagen entera o al alejarse con los botones: la imagen se mueve debajo', () => {
    deck.underPointer = [face(possible)]
    for (const label of ['Ver la imagen entera', 'Alejar']) {
      expect(rest()).toHaveLength(1)
      act(() => page.querySelector<HTMLButtonElement>(`button[aria-label="${label}"]`)!.click())
      expect(lines()).toEqual([])
    }
  })

  it('se va al mover el ratón y sale al tocar una zona', () => {
    deck.underPointer = [face(possible)]
    rest()
    act(() => deck.props.onHover({ x: 120, y: 100, picked: true }))
    expect(lines()).toEqual([])
    act(() => deck.props.onClick({ x: 120, y: 100, picked: true }))
    expect(lines()).toHaveLength(1)
  })
})

describe('las capas de contexto', () => {
  /** Las capas que el visor le da a deck.gl. */
  const layerIds = () => (deck.props as unknown as { layers: { id: string }[] }).layers.map((l) => l.id)
  /** La casilla de una capa de contexto en «Capas ▾», si la hay: su nombre va delante de su nota. */
  const switchFor = (name: string) => {
    const capas = [...page.querySelectorAll('button')].find((b) => b.textContent === 'Capas ▾')!
    if (capas.getAttribute('aria-expanded') !== 'true') act(() => capas.click())
    return [...page.querySelectorAll('[aria-label="Contexto"] label')]
      .find((l) => l.textContent?.startsWith(name))
      ?.querySelector<HTMLInputElement>('input')
  }

  it('las que trae el análisis, con su casilla en «Capas ▾»: el agua, encendida al abrir, como en el mapa de B', async () => {
    const unplaced = [makeContextLayer('water', { lonlat: false }), makeContextLayer('urban', { ok: false })]
    await show({ ...analysis, context_layers: unplaced })
    expect(layerIds()).toContain('context-water-pixel')
    expect(switchFor('Agua')!.checked).toBe(true)
    // Sin situar en el mapa, la ciudad no aplica: no tiene interruptor.
    expect(switchFor('Ciudad')).toBeUndefined()
    act(() => switchFor('Agua')!.click())
    expect(layerIds()).not.toContain('context-water-pixel')
  })

  it('un análisis guardado antes del contrato 1.9.0, sin capas de contexto, no tiene sus casillas', async () => {
    await show()
    expect(switchFor('Agua')).toBeUndefined()
    expect(switchFor('Ciudad')).toBeUndefined()
  })
})
