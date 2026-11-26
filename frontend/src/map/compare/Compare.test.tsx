// @vitest-environment jsdom
import type {
  JumpToOptions,
  Map as MapLibreMap,
  RasterDEMSourceSpecification,
  StyleSpecification,
  TerrainSpecification,
} from 'maplibre-gl'
import { act, useState } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { Background } from '../basemap'
import { Compare } from './Compare'
import type { CompareSides } from './sides'

/** El segundo mapa, de mentira: MapLibre necesita WebGL, que jsdom no tiene. Guarda lo que le llega de fuera y, como
 *  MapLibre, pide un fotograma (`triggerRepaint`) cuando su cámara cambia. */
const SecondMap = vi.hoisted(
  () =>
    class {
      static created: InstanceType<typeof SecondMap>[] = []
      options: { container: HTMLElement; interactive?: boolean }
      style: StyleSpecification
      camera: JumpToOptions = {}
      terrain: { exaggeration: number } | null = null
      sizes = 0
      paints = 0
      removed = false
      private listeners = new Map<string, Set<() => void>>()
      constructor(options: { container: HTMLElement; style: StyleSpecification; interactive?: boolean }) {
        this.options = options
        this.style = options.style
        SecondMap.created.push(this)
      }
      on(type: string, listener: () => void) {
        if (!this.listeners.has(type)) this.listeners.set(type, new Set())
        this.listeners.get(type)!.add(listener)
        return this
      }
      triggerRepaint() {}
      jumpTo(camera: JumpToOptions) {
        this.camera = camera
        this.triggerRepaint()
        return this
      }
      setStyle(style: StyleSpecification) {
        this.style = style
        return this
      }
      setSourceTileLodParams() {
        return this
      }
      resize() {
        this.sizes++
        return this
      }
      redraw() {
        this.paints++
        return this
      }
      remove() {
        this.removed = true
      }
    },
)
vi.mock('maplibre-gl', async (importOriginal) => ({
  ...(await importOriginal<typeof import('maplibre-gl')>()),
  Map: SecondMap,
}))

const DEM: RasterDEMSourceSpecification = { type: 'raster-dem', tiles: ['relief://x/{z}/{x}/{y}'], tileSize: 256 }

/** El mapa principal, de mentira: su contenedor de 1.000 px con el lienzo, su cámara, su relieve y sus eventos. */
function mainMap() {
  const container = document.body.appendChild(document.createElement('div'))
  const canvasContainer = container.appendChild(document.createElement('div'))
  const canvas = canvasContainer.appendChild(document.createElement('canvas'))
  let width = 1000
  Object.defineProperty(container, 'clientWidth', { get: () => width })
  container.getBoundingClientRect = () => ({ left: 0, top: 0, width, height: 600 }) as DOMRect
  const camera = {
    center: { lng: -4.4, lat: 40.5 },
    elevation: 0,
    zoom: 11,
    bearing: 0,
    pitch: 0,
    roll: 0,
    padding: { top: 96, bottom: 76, left: 56, right: 388 },
  }
  const listeners = new Map<string, Set<() => void>>()
  const state = {
    terrain: null as TerrainSpecification | null,
    live: null as { exaggeration: number } | null,
    /** Los fotogramas que le han pedido. */
    frames: 0,
  }
  const map = {
    getContainer: () => container,
    getCanvasContainer: () => canvasContainer,
    getCanvas: () => canvas,
    getCenter: () => camera.center,
    getCenterElevation: () => camera.elevation,
    getZoom: () => camera.zoom,
    getBearing: () => camera.bearing,
    getPitch: () => camera.pitch,
    getRoll: () => camera.roll,
    getPadding: () => camera.padding,
    getMaxPitch: () => 80,
    getTerrain: () => state.terrain,
    get terrain() {
      return state.live
    },
    getSource: (id: string) => (id === 'terrain' ? { serialize: () => DEM } : undefined),
    getSky: () => undefined,
    triggerRepaint: () => state.frames++,
    on: (type: string, listener: () => void) => {
      if (!listeners.has(type)) listeners.set(type, new Set())
      listeners.get(type)!.add(listener)
    },
    off: (type: string, listener: () => void) => listeners.get(type)?.delete(listener),
  }
  const fire = (type: string) => act(() => listeners.get(type)?.forEach((listener) => listener()))
  return {
    map: map as unknown as MapLibreMap,
    container,
    canvasContainer,
    camera,
    state,
    fire,
    listening: () => [...listeners.values()].reduce((n, set) => n + set.size, 0),
    setWidth: (w: number) => (width = w),
  }
}

/** El estilo de cada fondo: una imagen con su nombre. */
const styleFor = (side: Background): StyleSpecification => ({
  version: 8,
  sources: { [side]: { type: 'image', url: `/${side}.webp`, coordinates: [[0, 1], [1, 1], [1, 0], [0, 0]] } },
  layers: [{ id: side, type: 'raster', source: side }],
})
const ALL: Background[] = ['orthophoto', 'smoke_free', 'true_color', 'swir']

let root: Root
let page: HTMLElement
let main: ReturnType<typeof mainMap>
let changes: CompareSides[]

beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  page = document.body.appendChild(document.createElement('div'))
  root = createRoot(page)
  main = mainMap()
  changes = []
  SecondMap.created = []
})

afterEach(() => {
  act(() => root.unmount())
  page.remove()
  main.container.remove()
  vi.unstubAllGlobals()
})

/** Comparar abierto, con los lados en un estado como el que tendrá el mapa. */
function open(sides: CompareSides, available = ALL) {
  function Harness() {
    const [current, setCurrent] = useState(sides)
    return (
      <Compare
        map={main.map}
        styleFor={styleFor}
        available={available}
        sides={current}
        onChange={(next) => {
          changes.push(next)
          setCurrent(next)
        }}
      />
    )
  }
  act(() => root.render(<Harness />))
}
const second = () => SecondMap.created.at(-1)!
const close = () => act(() => root.render(null))

describe('el segundo mapa', () => {
  it('al abrir, uno no interactivo encima del lienzo del principal, con el fondo de la derecha y recortado a la derecha de la cortina', () => {
    open({ left: 'orthophoto', right: 'smoke_free' })
    const [canvas, overlay] = [...main.canvasContainer.children]
    expect(canvas!.tagName).toBe('CANVAS')
    expect(overlay).toBe(second().options.container)
    expect(second().options.interactive).toBe(false)
    expect(second().style.layers.map((l) => l.id)).toEqual(['smoke_free'])
    expect(second().options.container.style.clipPath).toBe('inset(0 0 0 500px)')
  })

  it('al cerrar, se quita entero: el mapa, su lienzo y lo que escuchaba del principal', () => {
    const before = main.listening()
    open({ left: 'orthophoto', right: 'smoke_free' })
    close()
    expect(second().removed).toBe(true)
    expect(main.canvasContainer.children).toHaveLength(1)
    expect(main.listening()).toBe(before)
  })
})

describe('la misma cámara y el mismo relieve que el principal', () => {
  it('en cada move: el centro y su altura, el zoom, el rumbo, la inclinación y el padding de la interfaz', () => {
    open({ left: 'orthophoto', right: 'smoke_free' })
    Object.assign(main.camera, { center: { lng: -4.2, lat: 40.6 }, elevation: 1350, zoom: 13.2, bearing: -15, pitch: 70 })
    main.fire('move')
    expect(second().camera).toEqual({
      center: { lng: -4.2, lat: 40.6 },
      elevation: 1350,
      zoom: 13.2,
      bearing: -15,
      pitch: 70,
      padding: { top: 96, bottom: 76, left: 56, right: 388 },
    })
  })

  it('se pinta justo después del principal, en su mismo fotograma y una sola vez', () => {
    open({ left: 'orthophoto', right: 'smoke_free' })
    main.fire('render')
    const [frames, paints] = [main.state.frames, second().paints]
    main.camera.bearing = 30
    main.fire('move')
    expect(main.state.frames).toBe(frames + 1) // el fotograma que pide al moverse se lo pide al principal
    expect(second().paints).toBe(paints) // y no se pinta por su cuenta
    main.fire('render')
    expect(second().paints).toBe(paints + 1)
    main.fire('render') // el principal se pinta otra vez por lo suyo: el segundo no ha cambiado
    expect(second().paints).toBe(paints + 1)
  })

  it('el relieve que pone o quita el principal, con su fuente', () => {
    open({ left: 'orthophoto', right: 'smoke_free' })
    expect(second().style).not.toHaveProperty('terrain')
    main.state.terrain = { source: 'terrain', exaggeration: 2.5 }
    main.fire('terrain')
    expect(second().style.terrain).toEqual({ source: 'terrain', exaggeration: 2.5 })
    expect(second().style.sources.terrain).toEqual(DEM)
    main.state.terrain = null
    main.fire('terrain')
    expect(second().style).not.toHaveProperty('terrain')
  })

  it('con la exageración del relieve con la que se ha pintado el principal, que en 3D cambia con la inclinación', () => {
    open({ left: 'orthophoto', right: 'smoke_free' })
    main.fire('render')
    const paints = second().paints
    second().terrain = { exaggeration: 2.5 }
    main.state.live = { exaggeration: 0.8 }
    main.fire('render')
    expect(second().terrain!.exaggeration).toBe(0.8)
    expect(second().paints).toBe(paints + 1)
  })

  it('cambia de tamaño con el principal, y la cortina sigue en su fracción del ancho', () => {
    open({ left: 'orthophoto', right: 'smoke_free' })
    main.setWidth(800)
    main.fire('resize')
    expect(second().sizes).toBe(1)
    expect(second().options.container.style.clipPath).toBe('inset(0 0 0 400px)')
    expect(main.container.querySelector<HTMLElement>('.compare-curtain')!.style.left).toBe('400px')
  })
})

describe('los selectores de cada lado', () => {
  const select = (label: string) => main.container.querySelector<HTMLSelectElement>(`select[aria-label="${label}"]`)!
  const choose = (label: string, value: string) =>
    act(() => {
      select(label).value = value
      select(label).dispatchEvent(new Event('change', { bubbles: true }))
    })

  it('ofrecen los fondos del análisis, con el de cada lado elegido', () => {
    open({ left: 'orthophoto', right: 'true_color' }, ['orthophoto', 'true_color', 'swir'])
    expect([...select('Fondo de la izquierda').options].map((o) => o.text)).toEqual([
      '◀ Ortofoto',
      '◀ True Color',
      '◀ SWIR',
    ])
    expect([...select('Fondo de la derecha').options].map((o) => o.value)).toEqual(['orthophoto', 'true_color', 'swir'])
    expect(select('Fondo de la izquierda').value).toBe('orthophoto')
    expect(select('Fondo de la derecha').value).toBe('true_color')
  })

  it('el de la derecha avisa del cambio y pone su fondo en el segundo mapa', () => {
    open({ left: 'orthophoto', right: 'smoke_free' })
    choose('Fondo de la derecha', 'swir')
    expect(changes).toEqual([{ left: 'orthophoto', right: 'swir' }])
    expect(second().style.layers.map((l) => l.id)).toEqual(['swir'])
  })

  it('el de la izquierda avisa del cambio: ese fondo va en el mapa principal', () => {
    open({ left: 'orthophoto', right: 'smoke_free' })
    choose('Fondo de la izquierda', 'true_color')
    expect(changes).toEqual([{ left: 'true_color', right: 'smoke_free' }])
    expect(second().style.layers.map((l) => l.id)).toEqual(['smoke_free'])
  })

  const shortcut = (label: string) =>
    [...main.container.querySelectorAll<HTMLButtonElement>('.compare-shortcut')].find((b) => b.textContent === label)

  it('los dos atajos ponen sus dos fondos, y se marca el que está puesto', () => {
    open({ left: 'orthophoto', right: 'smoke_free' })
    expect(shortcut('Antes | Ahora')!.getAttribute('aria-pressed')).toBe('true')
    expect(shortcut('True Color | SWIR')!.getAttribute('aria-pressed')).toBe('false')
    act(() => shortcut('True Color | SWIR')!.click())
    expect(changes).toEqual([{ left: 'true_color', right: 'swir' }])
    expect(shortcut('True Color | SWIR')!.getAttribute('aria-pressed')).toBe('true')
    act(() => shortcut('Antes | Ahora')!.click())
    expect(changes.at(-1)).toEqual({ left: 'orthophoto', right: 'smoke_free' })
  })

  it('solo los atajos que puede el análisis: sin la SWIR, no hay «True Color | SWIR»', () => {
    open({ left: 'orthophoto', right: 'true_color' }, ['orthophoto', 'true_color'])
    expect(shortcut('True Color | SWIR')).toBeUndefined()
    expect(shortcut('Antes | Ahora')).toBeDefined()
  })
})

describe('la cortina', () => {
  const handle = () => main.container.querySelector<HTMLElement>('[role="slider"]')!
  const clip = () => second().options.container.style.clipPath

  beforeEach(() => {
    HTMLElement.prototype.setPointerCapture = () => {} // jsdom no la tiene
  })

  it('se mueve con las flechas cuando el asa tiene el foco, sin llegar a los atajos de la página', () => {
    open({ left: 'orthophoto', right: 'smoke_free' })
    const shortcuts = vi.fn()
    window.addEventListener('keydown', shortcuts)
    act(() => handle().focus())
    for (let i = 0; i < 5; i++)
      act(() => handle().dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowLeft', bubbles: true })))
    window.removeEventListener('keydown', shortcuts)
    expect(handle().getAttribute('aria-valuenow')).toBe('25')
    expect(handle().getAttribute('aria-valuetext')).toBe('25 % Ortofoto, 75 % Sin humo')
    expect(clip()).toBe('inset(0 0 0 250px)')
    expect(shortcuts).not.toHaveBeenCalled()
  })

  it('se arrastra por el asa con el ratón o con el dedo, sin salir del 5 al 95 % del ancho', () => {
    open({ left: 'orthophoto', right: 'smoke_free' })
    const pointer = (type: string, clientX: number) =>
      act(() => handle().dispatchEvent(new PointerEvent(type, { bubbles: true, pointerId: 7, clientX })))
    pointer('pointerdown', 500)
    pointer('pointermove', 300)
    expect(clip()).toBe('inset(0 0 0 300px)')
    pointer('pointermove', 990)
    expect(clip()).toBe('inset(0 0 0 950px)')
    pointer('pointerup', 990)
    pointer('pointermove', 200)
    expect(clip()).toBe('inset(0 0 0 950px)')
  })
})
