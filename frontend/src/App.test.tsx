// @vitest-environment jsdom
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { Analysis, Layer, NearbySettlement } from '@/api/types'
import type { GalleryEntry } from '@/gallery/entries'
import type { MapViewControl } from '@/map/ViewTabs'
import { makeAnalysis, makeLayer } from '@/viewer/fixtures'

import App from './App'

// El visor de verdad pinta con WebGL, que jsdom no tiene. Este dice qué análisis enseña, o falla al pintar.
const viewer = vi.hoisted(() => ({ fails: false }))
vi.mock('@/viewer/Viewer', () => ({
  Viewer: ({ url }: { url: string }) => {
    if (viewer.fails) throw new Error('el visor no puede pintar este análisis')
    return <p>Visor con {url}</p>
  },
}))

// El mapa de verdad también pinta con WebGL. Este dice su vista a la barra de arriba, como el de verdad, y la cambia
// cuando se la piden.
vi.mock('@/map/MapView', async () => {
  const { useEffect, useState } = await import('react')
  return {
    MapView: ({ onViewControl }: { onViewControl?: (control: MapViewControl | null) => void }) => {
      const [terrainView, setTerrainView] = useState(false)
      useEffect(() => {
        onViewControl?.({
          terrainView,
          no3dReason: null,
          to2d: () => setTerrainView(false),
          to3d: () => setTerrainView(true),
        })
        return () => onViewControl?.(null)
      }, [onViewControl, terrainView])
      return <p>Mapa en {terrainView ? '3D' : '2D'}</p>
    },
  }
})

const GALLERY: GalleryEntry[] = [
  { slug: 'a', title: 'Resultado A (Huelva), 8 ago 2026', description: '', id: 'huella-a', path: 'a/analysis.json' },
  { slug: 'b', title: 'Resultado B, 26 jul 2026', description: '', id: 'huella-b', path: 'b/analysis.json' },
]
const A = '/results/a/analysis.json'
const B = '/results/b/analysis.json'

/** Lo que sirve la red falsa para cada análisis: el análisis o un código de error. */
let served: Record<string, Analysis | number>
let requests: string[]
let root: Root
let page: HTMLElement

/** Deja que acaben las peticiones y lo que la app pinta con ellas. */
async function settle() {
  await act(() => new Promise((resolve) => setTimeout(resolve, 0)))
}

async function start(search = '') {
  window.history.replaceState(null, '', `/${search}`)
  page = document.body.appendChild(document.createElement('div'))
  root = createRoot(page)
  await act(async () => root.render(<App />))
  await settle()
}

/** Abre un resultado del desplegable «Abrir un resultado o analizar un par», abriéndolo antes desde el título. */
async function open(name: string) {
  if (!dialog() || dialog()!.hidden)
    await act(async () => page.querySelector<HTMLButtonElement>('.title-btn')!.click())
  const button = [...page.querySelectorAll<HTMLButtonElement>('.open-dialog .result')].find((b) =>
    b.textContent?.includes(name),
  )
  if (!button) throw new Error(`No está «${name}» en los resultados precalculados`)
  await act(async () => button.click())
  await settle()
}

async function press(key: string) {
  await act(async () => window.dispatchEvent(new KeyboardEvent('keydown', { key })))
}

const shown = () => page.textContent ?? ''
const loads = (url: string) => requests.filter((r) => r === url).length
const dialog = () => page.querySelector<HTMLElement>('.open-dialog')
const title = () => page.querySelector('.topbar h1')?.textContent

/** Un incendio: lo quemado probable y el fuego activo. */
const FIRE: Layer[] = [makeLayer('burned_area', ['high']), makeLayer('active_fire', ['nominal'])]

function settlement(name: string, meters: number, inside = false): NearbySettlement {
  return {
    name,
    lonlat: [-4.6, 40.3],
    distance: { value: meters, unit: 'm', range: [meters - 10, meters + 10], bound: null },
    bearing_deg: 282,
    front_lonlat: [-4.6, 40.3],
    population: 100,
    population_year: 2024,
    in_burned_area: inside,
  }
}

/** Un análisis situado en el mapa, con tres núcleos cercanos (uno dentro de lo quemado): abre en el mapa. */
const LOCATED: Analysis = {
  ...makeAnalysis(FIRE),
  external_sources: ['settlements'],
  extras: [{ name: 'nearby', status: 'done', reason: null, seconds: 1 }],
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
  nearby: {
    radius_m: 10_000,
    attribution: 'IGN · INE',
    settlements: [settlement('Piedralaves', 880), settlement('Costa de Madrid', 910), settlement('La Rinconada', 1600, true)],
  },
}

beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  viewer.fails = false
  served = { [A]: makeAnalysis(FIRE), [B]: makeAnalysis(FIRE) }
  requests = []
  // Los interruptores del formulario (Radix) miden su tamaño, y jsdom no trae ResizeObserver.
  vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })
  vi.stubGlobal('fetch', async (url: string) => {
    requests.push(url)
    const body = url === '/results/index.json' ? { results: GALLERY } : served[url]
    const status = typeof body === 'number' ? body : body ? 200 : 404
    return { ok: status === 200, status, json: async () => body }
  })
})

afterEach(() => {
  act(() => root.unmount())
  page.remove()
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('cada vez que se abre un análisis, se carga', () => {
  it('el enlace abre su resultado, y volver a abrirlo desde el desplegable lo carga otra vez', async () => {
    await start('?resultado=a')
    expect(shown()).toContain(`Visor con ${A}`)
    expect(loads(A)).toBe(1)
    expect(window.location.search).toBe('?resultado=a')

    await open('Resultado A')
    expect(loads(A)).toBe(2)
    expect(shown()).toContain(`Visor con ${A}`)
    expect(window.location.search).toBe('?resultado=a')
  })

  it('tras un error al cargarlo, volver a abrirlo lo intenta otra vez', async () => {
    served[A] = 500
    await start()
    await open('Resultado A')
    expect(shown()).toContain('No se pudo cargar el análisis (500).')

    served[A] = makeAnalysis(FIRE)
    await open('Resultado A')
    expect(shown()).toContain(`Visor con ${A}`)
  })
})

describe('abrir u analizar, en el título de la barra', () => {
  it('sin nada abierto, el desplegable se abre solo, con los precalculados y el par que se analiza', async () => {
    await start()
    expect(title()).toBe('Ningún análisis abierto')
    expect(dialog()?.hidden).toBe(false)
    expect(dialog()?.textContent).toContain('Análisis disponibles')
    expect(dialog()?.textContent).toContain('Suelta aquí la True Color y la SWIR')
  })

  it('al abrir un resultado se cierra; el título y la tecla O lo vuelven a abrir, y Esc lo cierra', async () => {
    await start()
    await open('Resultado B')
    expect(dialog()?.hidden).toBe(true)
    expect(title()).toBe('Incendio de Resultado B')

    await act(async () => page.querySelector<HTMLButtonElement>('.title-btn')!.click())
    expect(dialog()?.hidden).toBe(false)
    expect(page.querySelector('.result[aria-current="true"]')?.textContent).toContain('abierto')
    await press('Escape')
    expect(dialog()?.hidden).toBe(true)
    await press('o')
    expect(dialog()?.hidden).toBe(false)
  })
})

describe('la barra de arriba, las fichas y el pie', () => {
  it('el nombre del incendio con su provincia; el análisis y su contrato, en la ficha de la entrada y no en el pie', async () => {
    served[A] = { ...makeAnalysis(FIRE), id: 'huella-a-123', schema_version: '1.2.0' }
    await start('?resultado=a')
    expect(title()).toBe('Incendio de Resultado A')
    expect(page.querySelector('.title-btn .sub')?.textContent).toBe('Huelva')
    expect(page.querySelector('.footer')?.textContent).not.toContain('huella-a-123')
    expect(page.textContent).toContain('huella-a-123 · contrato 1.2.0')
    expect(page.querySelector('.chips')?.textContent).toContain('Sin situar')
    // Sin situar, el visor: 2D | 3D no salen (ADR 0004).
    expect(page.querySelector('.view-slot')?.hasAttribute('hidden')).toBe(true)
  })

  it('sin franjas de clasificación: es la app real', async () => {
    served[A] = makeAnalysis(FIRE)
    await start('?resultado=a')
    expect(page.querySelector('.strip')).toBeNull()
    expect(page.textContent).not.toMatch(/sin clasificar/i)
  })

  it('sin nada por encima del nivel bajo, el título no habla de un incendio', async () => {
    served[A] = makeAnalysis([makeLayer('burned_area', ['low'])])
    await start('?resultado=a')
    expect(title()).toBe('Sin incendio detectado en Resultado A')
  })
})

describe('un análisis que no se puede pintar no deja la página en blanco', () => {
  it('si falla el visor, lo dice, y la columna sigue', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    viewer.fails = true
    await start('?resultado=a')
    expect(shown()).toContain('No se pudo enseñar este análisis.')
    expect(page.querySelector('.column')?.textContent).toContain('Situación')

    viewer.fails = false
    await open('Resultado B')
    expect(shown()).toContain(`Visor con ${B}`)
  })

  it('si falla la columna, lo dice, y el visor sigue', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    // Sin `timings`, la columna no puede pintar.
    served[A] = { ...makeAnalysis(FIRE), timings: undefined } as unknown as Analysis
    await start('?resultado=a')
    expect(shown()).toContain('No se pudo enseñar el panel de este análisis.')
    expect(shown()).toContain(`Visor con ${A}`)

    await open('Resultado B')
    expect(shown()).not.toContain('No se pudo enseñar el panel')
  })
})

describe('la columna: la lista de núcleos y la ficha', () => {
  it('primero los de dentro del área quemada; al pulsar uno se abre su ficha, y Esc la cierra', async () => {
    served[A] = LOCATED
    await start('?resultado=a')
    const rows = () => [...page.querySelectorAll<HTMLButtonElement>('.column .row')]
    expect(rows().map((r) => r.querySelector('.name')?.firstChild?.textContent)).toEqual([
      'La Rinconada',
      'Piedralaves',
      'Costa de Madrid',
    ])
    await act(async () => rows()[1]!.click())
    expect(page.querySelector('.inspector h2')?.textContent).toContain('Piedralaves')
    expect(page.querySelector('.inspector')?.textContent).toContain('al oeste del frente activo · 282°')
    expect(rows()[1]!.getAttribute('aria-pressed')).toBe('true')

    await press('Escape')
    expect(page.querySelector('.inspector')).toBeNull()
  })

  it('las teclas 1 y 2 cambian de pestaña, y P despliega el parte', async () => {
    served[A] = LOCATED
    await start('?resultado=a')
    const selected = () => page.querySelector('.tabs [aria-selected="true"]')?.textContent
    expect(selected()).toBe('Núcleos3')
    await press('1')
    expect(selected()).toBe('Zonas0')
    await press('2')
    expect(selected()).toBe('Núcleos3')

    expect(page.querySelector('[data-sitrep]')).toBeNull()
    await press('p')
    expect(page.querySelector('[data-sitrep]')?.textContent).toContain('PARTE DE SITUACIÓN · SITREP')
    expect(page.querySelector('[data-sitrep]')?.textContent).toContain('Dentro: La Rinconada')
  })

  it('los núcleos bajo el humo de la imagen llevan el icono de la nube, y su ficha lo dice', async () => {
    const square: [number, number][] = [
      [-4.7, 40.2],
      [-4.5, 40.2],
      [-4.5, 40.4],
      [-4.7, 40.4],
      [-4.7, 40.2],
    ]
    const smoke: Layer = {
      ...makeLayer('smoke', ['nominal']),
      contours: {
        pixel: { type: 'FeatureCollection', features: [] },
        lonlat: {
          type: 'FeatureCollection',
          features: [
            {
              type: 'Feature',
              geometry: { type: 'MultiPolygon', coordinates: [[square]] },
              properties: { level: 'nominal', reasons: [] },
            },
          ],
        },
      },
    }
    served[A] = {
      ...LOCATED,
      layers: [...FIRE, smoke],
      nearby: { ...LOCATED.nearby!, settlements: [settlement('Piedralaves', 880), { ...settlement('Lejos', 900), lonlat: [-3, 41] }] },
    }
    await start('?resultado=a')
    const rows = [...page.querySelectorAll<HTMLButtonElement>('.column .row')]
    expect(rows.map((r) => r.querySelector('.smoke-mark') !== null)).toEqual([true, false])
    expect(rows[0]!.querySelector('.smoke-mark')?.getAttribute('title')).toBe(
      'Bajo el humo de la imagen: el True Color no ve el suelo',
    )
    await act(async () => rows[0]!.click())
    expect(page.querySelector('.inspector')?.textContent).toContain('bajo el humo de la imagen')
  })

  it('«? atajos», en el pie, abre la ayuda; pulsar dentro no la cierra, y fuera sí', async () => {
    await start('?resultado=a')
    await act(async () => page.querySelector<HTMLButtonElement>('.footer .keys')!.click())
    expect(page.querySelector('.help')?.textContent).toContain('Atajos de teclado')
    await act(async () => page.querySelector('.help td')!.dispatchEvent(new Event('pointerdown', { bubbles: true })))
    expect(page.querySelector('.help')).not.toBeNull()
    await act(async () => document.body.dispatchEvent(new Event('pointerdown', { bubbles: true })))
    expect(page.querySelector('.help')).toBeNull()
  })

  it('soltar archivos enseña el velo, y al soltarlos en la zona del desplegable se va y quedan puestos', async () => {
    URL.createObjectURL = () => 'blob:miniatura'
    URL.revokeObjectURL = () => {}
    await start()
    const file = new File(['x'], '2026-08-08_Sentinel-2_L2A_True_color.jpg', { type: 'image/jpeg' })
    /** Un evento de arrastre con archivos, como el del navegador (jsdom no trae DataTransfer). */
    const drag = (type: string) => {
      const event = new Event(type, { bubbles: true, cancelable: true })
      Object.defineProperty(event, 'dataTransfer', { value: { types: ['Files'], files: [file] } })
      return event
    }
    await act(async () => page.querySelector('.scene')!.dispatchEvent(drag('dragenter')))
    expect(page.querySelector('.drop-veil')).not.toBeNull()
    await act(async () => page.querySelector('.drop-zone')!.dispatchEvent(drag('drop')))
    expect(page.querySelector('.drop-veil')).toBeNull()
    expect(page.querySelector('.slot small')?.textContent).toBe('2026-08-08_Sentinel-2_L2A_True_color.jpg')
  })

  it('la búsqueda encuentra un núcleo sin tildes y lo elige', async () => {
    served[A] = LOCATED
    await start('?resultado=a')
    const input = page.querySelector<HTMLInputElement>('.search input')!
    await act(async () => {
      const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!
      set.call(input, 'rinconada')
      input.dispatchEvent(new Event('input', { bubbles: true }))
    })
    const found = [...page.querySelectorAll<HTMLButtonElement>('.search-results button')]
    expect(found.map((b) => b.textContent)).toEqual(['La Rinconadadentro'])
    await act(async () => found[0]!.click())
    expect(page.querySelector('.inspector h2')?.textContent).toContain('La Rinconada')
  })
})

describe('2D | 3D, en la barra de arriba', () => {
  const headerButton = (name: string) =>
    [...page.querySelectorAll<HTMLButtonElement>('.view-slot button')].find((b) => b.textContent === name)!

  it('cambian la vista del mapa', async () => {
    served[A] = LOCATED
    await start('?resultado=a')
    expect(shown()).toContain('Mapa en 2D')
    expect(page.querySelector('.view-slot')?.hasAttribute('hidden')).toBe(false)
    await act(async () => headerButton('3D').click())
    expect(shown()).toContain('Mapa en 3D')
    expect(headerButton('3D').getAttribute('aria-pressed')).toBe('true')
  })

  it('al abrir otro análisis, su mapa abre en 2D aunque el de antes se quedara en 3D', async () => {
    served[A] = LOCATED
    served[B] = LOCATED
    await start('?resultado=a')
    await act(async () => headerButton('3D').click())
    await open('Resultado B')
    expect(shown()).toContain('Mapa en 2D')
    expect(headerButton('2D').getAttribute('aria-pressed')).toBe('true')
  })
})

// ── La línea de tiempo y las carreteras, con las capas precalculadas del par ──────────────────────

/** Una malla de viento de un punto por esquina, con el mismo viento en todos: `u` al este y `v` al norte, en km/h. */
const wind = (utc: string, u: number, v: number) => ({
  lats: [40.2, 40.6],
  lons: [-4.8, -4.2],
  paso: 0.6,
  fuente: 'ECMWF IFS (Open-Meteo)',
  utc,
  suelo: { u: [u, u, u, u], v: [v, v, v, v] },
  alto: { u: [0, 0, 0, 0], v: [0, 0, 0, 0] },
})

/** La propagación desde el par: llega a Costa de Madrid a los 473 min y a Piedralaves a los 951; La Rinconada
 *  ya ardía. */
const PROPAGATION = {
  analysis_id: 'huella-a',
  zone: 'sierra-oeste-2026',
  fuel_source: 'worldcover',
  attribution: 'Combustible (plan B de R04): ESA WorldCover 2021',
  start_utc: '2026-07-26T11:15:00+00:00',
  seconds: 13,
  hours: [3, 6, 12, 24],
  k: { low: 0.55, central: 0.8, high: 0.89 },
  reaches_edge: false,
  new_area_ha: {
    '3': { low: 976, central: 1631, high: 1889 },
    '6': { low: 2619, central: 4340, high: 5050 },
    '12': { low: 6217, central: 10_423, high: 11_903 },
    '24': { low: 14_478, central: 23_152, high: 25_938 },
  },
  isochrones: { type: 'FeatureCollection', features: [] },
  bands: {
    corners_lonlat: [
      [-4.9, 40.6],
      [-4.0, 40.6],
      [-4.0, 40.1],
      [-4.9, 40.1],
    ],
    images: { '3': 'propagacion-3h.png', '6': 'propagacion-6h.png', '12': 'propagacion-12h.png', '24': 'propagacion-24h.png' },
  },
  settlements: [
    { name: 'Piedralaves', lonlat: [-4.6, 40.3], arrival_min: 951 },
    { name: 'Costa de Madrid', lonlat: [-4.6, 40.3], arrival_min: 473 },
    { name: 'La Rinconada', lonlat: [-4.6, 40.3], arrival_min: 0 },
  ],
  wind: { '3': wind('14:15', 3, 4), '6': wind('17:15', 6, 8), '12': wind('23:15', 0, 5), '24': wind('11:15', 6, 8) },
  ems_contrast: {
    products: ['EMSR900_AOI03_DEL_M3'],
    ems_new_ha: 11_102,
    model_ha: 18_722,
    recall: 0.367,
    precision: 0.218,
    jaccard: 0.158,
  },
}

const day = (date: string, burned: number, fire: number, smoke: number) => ({
  date,
  measures: {
    burned_area: { value: burned, unit: 'ha', range: [burned * 0.9, burned * 1.1], bound: null },
    active_fire: { value: fire, unit: 'ha', range: [fire * 0.5, fire * 1.7], bound: null },
    smoke: { value: smoke, unit: 'ha', range: [smoke, smoke], bound: null },
  },
  images: { true_color: 'tc.webp', burned_area: 'b.png', active_fire: 'f.png', smoke: 's.png' },
  wind: wind('11:00', 1, 1),
})

/** Los días anteriores del mismo incendio: el 24 jul ardió casi todo. */
const TIMELINE = {
  source: 'Nuestro análisis de cada escena',
  corners_lonlat: PROPAGATION.bands.corners_lonlat,
  days: [
    day('2026-07-16', 478, 8.8, 0),
    day('2026-07-21', 539, 0.1, 0),
    day('2026-07-23', 585, 0, 0),
    day('2026-07-24', 14_439, 155, 60_969),
  ],
  lines: { type: 'FeatureCollection', features: [] },
}

/** Lo afectado de dos carreteras: la M-501 pasa junto al fuego activo; la otra, sin código, solo la corta el
 *  perímetro. */
const ROADS = {
  analysis_id: 'huella-a',
  attribution: '© colaboradores de OpenStreetMap (ODbL)',
  near_active_fire_m: 500,
  roads: [
    {
      ref: 'M-501',
      name: 'Autovía de los Pantanos',
      road_class: 'motorway',
      states: ['near_active_fire', 'crosses_fire_perimeter', 'in_burned_area'],
      crossings: 34,
      crossings_lonlat: [],
      burned_length_m: 10_895,
      active_fire_distance_m: 192,
      label_lonlat: [-4.28, 40.38],
      geometry: { type: 'MultiLineString', coordinates: [] },
      course: { type: 'MultiLineString', coordinates: [] },
      cut: { type: 'MultiLineString', coordinates: [] },
      at_risk: { type: 'MultiLineString', coordinates: [] },
    },
    {
      ref: null,
      name: 'Carretera de Ávila',
      road_class: 'primary',
      states: ['crosses_fire_perimeter', 'in_burned_area'],
      crossings: 4,
      crossings_lonlat: [],
      burned_length_m: 3027,
      active_fire_distance_m: 2674,
      label_lonlat: [-4.52, 40.42],
      geometry: { type: 'MultiLineString', coordinates: [] },
      course: { type: 'MultiLineString', coordinates: [] },
      cut: { type: 'MultiLineString', coordinates: [] },
      at_risk: { type: 'MultiLineString', coordinates: [] },
    },
  ],
  unnamed: { segments: 39, burned_length_m: 8118 },
}

/** Una capa con su área en hectáreas. */
const measured = (layer: Layer, value: number, range: [number, number]): Layer => {
  const area = { value, unit: 'ha' as const, range, bound: null }
  return { ...layer, measures: { area, perimeter: area, by_level: [], component_count: 1, components: [] } }
}

/** El par A, situado, con su imagen del 26 jul a las 13:15 h. pen., sus cifras y sus capas precalculadas (todas, salvo
 *  las que se quiten). */
function withLayers(without: ('roads' | 'propagation' | 'timeline')[] = []) {
  served[A] = {
    ...LOCATED,
    layers: [measured(FIRE[0]!, 31_525, [29_167, 33_977]), measured(FIRE[1]!, 184.7, [108, 276])],
    id: 'huella-a',
    acquisition_date: { value: '2026-07-26', source: 'declared', time: { utc: '11:15:00', source: 'approximate' } },
  }
  const files = { roads: ['carreteras.json', ROADS], propagation: ['propagacion.json', PROPAGATION], timeline: ['tiempo/tiempo.json', TIMELINE] }
  for (const [layer, [file, body]] of Object.entries(files))
    if (!without.includes(layer as 'roads')) served[`/capas/a/${file}`] = body as unknown as Analysis
}

const ticks = () => [...page.querySelectorAll<HTMLButtonElement>('.timeline .tick')]
const tick = (label: string) => ticks().find((t) => t.textContent === label)!
const current = () => page.querySelector('.timeline .tick[aria-pressed="true"]')?.textContent
const situation = () => page.querySelector('.column .situation')?.textContent ?? ''
const stepNote = () => page.querySelector('.step-note')?.textContent ?? ''
const listed = () =>
  [...page.querySelectorAll('.column .row:not(.zone):not(.road)')].map((r) => r.querySelector('.name')?.textContent)

describe('la línea de tiempo', () => {
  it('los días observados, el par y lo modelado desde él; abre en el par', async () => {
    withLayers()
    await start('?resultado=a')
    expect(ticks().map((t) => t.textContent)).toEqual([
      '16 JUL',
      '21 JUL',
      '23 JUL',
      '24 JUL',
      '26 JUL',
      '+3 H',
      '+6 H',
      '+12 H',
      '+24 H',
    ])
    expect(current()).toBe('26 JUL')
    expect(situation()).toContain('Área quemada≈ 31.500ha')
    expect(page.querySelector('.step-note')).toBeNull()
  })

  it('sin capas precalculadas, no hay línea de tiempo', async () => {
    served[A] = LOCATED
    await start('?resultado=a')
    expect(page.querySelector('.timeline')).toBeNull()
  })

  it('en lo modelado: la situación con el área nueva en horquilla, los núcleos alcanzados y su hora, y el rótulo', async () => {
    withLayers()
    await start('?resultado=a')
    expect(listed()).toEqual(['La RinconadaDENTRO100 hab', 'Piedralaves100 hab', 'Costa de Madrid100 hab'])

    await act(async () => tick('+24 H').click())
    expect(current()).toBe('+24 H')
    expect(situation()).toContain('Situación modelada')
    expect(situation()).toContain('26.07.2026 · 13:15 + 24 h')
    // Nunca una cifra sola: el área nueva, con la sensibilidad de la k.
    expect(situation()).toContain('hasta las 13:15 del 27 · 14.500–25.900 ha nuevas')
    expect(situation()).toContain('Núcleos alcanzados2núcleos')
    expect(situation()).toContain('≈ 200 hab · el primero a las 21:08')
    expect(situation()).toContain('Fuego activo · 26 jul185ha')
    expect(situation()).toContain('Viento · 11:15 UTC10km/h')
    expect(stepNote()).toContain('Modelado, no observado')
    expect(stepNote()).toContain('hasta +24 h desde el par (13:15 h. pen. del 27)')
    expect(stepNote()).toContain('el combustible de ESA WorldCover, con el que corre más')
    // Dentro → alcanzados, por hora de llegada → el resto, por distancia.
    expect(listed()).toEqual([
      'La RinconadaDENTRO100 hab',
      'Costa de Madridllega ~21:08 · modelado100 hab',
      // Al día siguiente: con su día, para que el orden por hora de llegada se lea bien.
      'Piedralavesllega ~05:06 del 27 · modelado100 hab',
    ])

    await act(async () => tick('+6 H').click())
    expect(situation()).toContain('Núcleos alcanzados0núcleos')
    expect(situation()).toContain('ninguno en este plazo')
    expect(listed()).toEqual(['La RinconadaDENTRO100 hab', 'Piedralaves100 hab', 'Costa de Madrid100 hab'])
  })

  it('en un día anterior: su situación, con lo que creció; lo elegido se suelta, y elegir algo vuelve al par', async () => {
    withLayers()
    await start('?resultado=a')
    const rows = () => [...page.querySelectorAll<HTMLButtonElement>('.column .row')]
    await act(async () => rows()[1]!.click())
    expect(page.querySelector('.inspector h2')?.textContent).toContain('Piedralaves')

    await act(async () => tick('24 JUL').click())
    expect(page.querySelector('.inspector')).toBeNull()
    expect(situation()).toContain('Situación observada24.07.2026')
    expect(situation()).toContain('Quemado · 24 jul≈ 14.400ha')
    expect(situation()).toContain('Desde el 23 jul+13.900ha')
    expect(stepNote()).toContain('ObservadoSentinel-2 del 24 jul · nuestro análisis de esa escena')
    expect(page.querySelector('.column .list')?.textContent).toContain('Del par (26 jul). Elige uno para volver a él.')

    await act(async () => tick('16 JUL').click())
    expect(situation()).toContain('Primera escena—')

    await act(async () => rows()[1]!.click())
    expect(current()).toBe('26 JUL')
    expect(page.querySelector('.inspector h2')?.textContent).toContain('Piedralaves')
  })

  it('← y → cambian de paso; el espacio y ▶ reproducen, un paso cada 1,7 s, hasta el final', async () => {
    withLayers()
    await start('?resultado=a')
    await press('ArrowRight')
    expect(current()).toBe('+3 H')
    await press('ArrowLeft')
    await press('ArrowLeft')
    expect(current()).toBe('24 JUL')

    vi.useFakeTimers()
    await act(async () => tick('+12 H').click())
    await press(' ')
    expect(page.querySelector('.timeline .play')?.textContent).toBe('❚❚')
    // Con el espacio mantenido, la tecla se repite: no alterna reproducir y parar.
    await act(async () => window.dispatchEvent(new KeyboardEvent('keydown', { key: ' ', repeat: true })))
    expect(page.querySelector('.timeline .play')?.textContent).toBe('❚❚')
    await act(async () => vi.advanceTimersByTime(1700))
    expect(current()).toBe('+24 H')
    // En el último paso se para; ▶ vuelve a empezar desde el primero.
    expect(page.querySelector('.timeline .play')?.textContent).toBe('▶')
    await act(async () => page.querySelector<HTMLButtonElement>('.timeline .play')!.click())
    expect(current()).toBe('16 JUL')
    await act(async () => vi.advanceTimersByTime(1700))
    expect(current()).toBe('21 JUL')
    vi.useRealTimers()
  })

  it('la pestaña Carreteras: el escudo o «s/c», su clase y sus estados; primero las que pasan junto al fuego', async () => {
    withLayers()
    await start('?resultado=a')
    await press('3')
    expect(page.querySelector('.tabs [aria-selected="true"]')?.textContent).toBe('Carreteras2')
    const roads = [...page.querySelectorAll<HTMLButtonElement>('.column .row.road')]
    expect(roads.map((r) => r.querySelector('.shield')?.textContent)).toEqual(['M-501', 's/c'])
    expect(roads[0]!.querySelector('.name')?.textContent).toBe('Autovía de los Pantanosautopista o autovía')
    expect(roads[0]!.querySelector('.states')?.textContent).toBe('190 m3411 km')
    expect(roads[0]!.querySelector('.states .hot')?.getAttribute('title')).toBe('junto al fuego activo, a 190 m')
    expect(roads[1]!.querySelector('.states')?.textContent).toBe('43,0 km')
    expect(page.querySelector('.column .list')?.textContent).toContain('Además, 39 tramos sin código ni nombre.')
    expect(page.querySelector('.column .list')?.textContent).toContain('© colaboradores de OpenStreetMap (ODbL)')

    await act(async () => roads[0]!.click())
    const card = page.querySelector('.inspector')?.textContent ?? ''
    expect(card).toContain('Carretera afectada · autopista o autovía')
    expect(card).toContain('M-501Autovía de los Pantanos')
    expect(card).toContain('Fuego activoa 190 m')
    expect(card).toContain('Perímetrolo cruza 34 veces')
    expect(card).toContain('Quemado11 km dentro del área quemada')
    expect(card).toContain('La imagen no sabe si está cerrada al tráfico')
  })

  it('las carreteras, en la búsqueda y en el parte', async () => {
    withLayers()
    await start('?resultado=a')
    const input = page.querySelector<HTMLInputElement>('.search input')!
    await act(async () => {
      const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!
      set.call(input, 'pantanos')
      input.dispatchEvent(new Event('input', { bubbles: true }))
    })
    const found = [...page.querySelectorAll<HTMLButtonElement>('.search-results button')]
    expect(found.map((b) => b.textContent)).toEqual(['M-501 Autovía de los Pantanoscarretera'])
    await act(async () => found[0]!.click())
    expect(page.querySelector('.inspector h2')?.textContent).toContain('Autovía de los Pantanos')

    await press('p')
    expect(page.querySelector('[data-sitrep]')?.textContent).toContain('4. CARRETERAS AFECTADAS (2)')
    expect(page.querySelector('[data-sitrep]')?.textContent).toContain('   M-501 (190 m) · Carretera de Ávila')
  })

  it('sin las carreteras precalculadas, la pestaña dice por qué', async () => {
    withLayers(['roads'])
    await start('?resultado=a')
    await press('3')
    expect(page.querySelector('.tabs [aria-selected="true"]')?.textContent).toBe('Carreteras0')
    expect(page.querySelector('.column .list')?.textContent).toContain(
      'Sin carreteras: no hay datos de carreteras para esta zona.',
    )
  })

  it('el contraste con Copernicus EMS, solo en la ficha del modelo, con sus fuentes', async () => {
    withLayers()
    await start('?resultado=a')
    await act(async () => tick('+24 H').click())
    expect(shown()).not.toContain('EMSR900')
    await act(async () => page.querySelector<HTMLButtonElement>('.step-note .sources')!.click())
    const card = page.querySelector('.inspector')?.textContent ?? ''
    expect(card).toContain('Propagación potencial · modelo')
    expect(card).toContain('Sensibilidad (k)0,80 (0,55–0,89)')
    expect(card).toContain('Modelo de propagación')
    expect(card).toContain('Desde26.07.2026 · 13:15 h. pen.')
    expect(card).toContain('CombustibleESA WorldCover (cobertura del suelo): el fuego corre más')
    expect(card).toContain(
      'de lo que ardió (11.102 ha), el 37 % cae dentro de lo modelado a +24 h; de lo modelado (18.722 ha), ardió el 22 %',
    )
    expect(card).toContain('EMSR900_AOI03_DEL_M3')
    expect(card).toContain('Combustible: ESA WorldCover 2021')
    expect(card).not.toMatch(/plan B|precalculad/i)
    await press('Escape')
    expect(page.querySelector('.inspector')).toBeNull()

    // Fuera de lo modelado se cierra, y no vuelve sola al volver a lo modelado.
    await act(async () => page.querySelector<HTMLButtonElement>('.step-note .sources')!.click())
    await act(async () => tick('26 JUL').click())
    expect(page.querySelector('.inspector')).toBeNull()
    await act(async () => tick('+3 H').click())
    expect(page.querySelector('.inspector')).toBeNull()
  })

  it('las capas precalculadas de otro análisis (la galería se rehízo sin ellas) no se usan', async () => {
    withLayers()
    served['/capas/a/carreteras.json'] = { ...ROADS, analysis_id: 'otro' } as unknown as Analysis
    served['/capas/a/propagacion.json'] = { ...PROPAGATION, analysis_id: 'otro' } as unknown as Analysis
    await start('?resultado=a')
    await press('3')
    expect(page.querySelector('.tabs [aria-selected="true"]')?.textContent).toBe('Carreteras0')
    // Sin propagación, la línea de tiempo se queda con los días anteriores y el par.
    expect(ticks().map((t) => t.textContent)).toEqual(['16 JUL', '21 JUL', '23 JUL', '24 JUL', '26 JUL'])
  })

  it('con el foco en el mapa, las flechas lo mueven a él, no la línea de tiempo', async () => {
    withLayers()
    await start('?resultado=a')
    const used = new KeyboardEvent('keydown', { key: 'ArrowRight', cancelable: true })
    used.preventDefault()
    await act(async () => window.dispatchEvent(used))
    expect(current()).toBe('26 JUL')
  })
})
