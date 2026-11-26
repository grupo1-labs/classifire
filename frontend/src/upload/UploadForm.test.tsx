// @vitest-environment jsdom
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { renderToStaticMarkup } from 'react-dom/server'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { GalleryEntry } from '@/gallery'

import { UploadForm } from './UploadForm'

const official: GalleryEntry = {
  slug: 'par-oficial',
  title: 'Par oficial del reto',
  description: '',
  id: 'c28d57c6213d079a',
  path: 'par-oficial/analysis.json',
  official: true,
  options: {
    scale_m: 20,
    swir_composite: 'B12-B8A-B04',
    main_fire_only: false,
    external_sources: ['reference_library', 'ems', 'basemap'],
    date: '2026-07-24',
  },
}
const other: GalleryEntry = { slug: 'x', title: 'X', description: '', id: 'x', path: 'x/analysis.json' }

const render = (gallery: GalleryEntry[]) => renderToStaticMarkup(<UploadForm onOpen={() => {}} gallery={gallery} />)
const checked = (html: string, id: string) =>
  new RegExp(`id="${id}"[^>]*aria-checked="true"|aria-checked="true"[^>]*id="${id}"`).test(html)

describe('el formulario trae las opciones del par oficial', () => {
  it('con el par oficial en la galería, la escala y los interruptores ya están puestos; la fecha, no', () => {
    const html = render([other, official])
    expect(html).toContain('value="20"')
    expect(html).not.toContain('value="2026-07-24"')
    expect(checked(html, 'external')).toBe(true)
    expect(checked(html, 'main-fire-only')).toBe(false)
    expect(html).toContain('Opciones del par oficial')
  })

  it('sin par oficial, vacío, con «Datos externos» encendido y lo demás por defecto', () => {
    const html = render([other])
    expect(html).not.toContain('value="20"')
    expect(checked(html, 'external')).toBe(true)
    expect(checked(html, 'main-fire-only')).toBe(true)
    expect(html).not.toContain('Opciones del par oficial')
  })

  it('una sola zona para los dos archivos, y los textos del glosario', () => {
    const html = render([official])
    expect(html.match(/type="file"/g)).toHaveLength(1)
    expect(html).toContain('multiple')
    expect(html).toContain('Abrir el análisis ya hecho de este par, sin esperar al nuevo')
    expect(html).not.toMatch(/guardado|caso preparado|casos preparados/)
  })
})

describe('el formulario acepta las bandas en bruto', () => {
  it('la zona admite GeoTIFF y JP2, y lo dice', () => {
    const html = render([])
    expect(html).toContain('accept="image/*,.tif,.tiff,.jp2"')
    expect(html).toContain('las bandas en bruto')
  })
})

describe('al elegir el par', () => {
  let root: Root
  let page: HTMLElement
  let opened: string[]

  function show(gallery: GalleryEntry[]) {
    act(() => root.render(<UploadForm onOpen={(url) => opened.push(url)} gallery={gallery} />))
  }

  /** Elige los archivos en la zona de subida, como el diálogo del navegador. */
  function choose(...files: File[]) {
    const input = page.querySelector<HTMLInputElement>('input[type="file"]')!
    Object.defineProperty(input, 'files', { configurable: true, value: files })
    act(() => input.dispatchEvent(new Event('change', { bubbles: true })))
  }

  const dateInput = () => page.querySelector<HTMLInputElement>('input[name="date"]')!
  const button = (text: string) => [...page.querySelectorAll('button')].find((b) => b.textContent?.startsWith(text))!

  beforeEach(() => {
    vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
    // Los interruptores (Radix) miden su tamaño, y las miniaturas son URL de los archivos: jsdom no trae ninguno.
    vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })
    URL.createObjectURL = () => 'blob:miniatura'
    URL.revokeObjectURL = () => {}
    page = document.body.appendChild(document.createElement('div'))
    root = createRoot(page)
    opened = []
  })

  afterEach(() => {
    act(() => root.unmount())
    page.remove()
    vi.unstubAllGlobals()
  })

  const niebla = '2026-08-08-00_00_2026-08-08-23_59_Sentinel-2_L2A_'

  it('la fecha sale del nombre de los archivos, como los exporta Copernicus Browser', () => {
    show([official])
    expect(dateInput().value).toBe('')
    choose(new File(['b'], `${niebla}SWIR.jpg`), new File(['a'], `${niebla}True_color.jpg`))
    expect(dateInput().value).toBe('2026-08-08')
    expect(page.textContent).toContain('Del nombre del archivo')
  })

  it('tocar otra opción no quita la fecha del nombre', () => {
    show([official])
    act(() => page.querySelector<HTMLButtonElement>('#external')!.click())
    choose(new File(['a'], `${niebla}True_color.jpg`), new File(['b'], `${niebla}SWIR.jpg`))
    act(() => page.querySelector<HTMLButtonElement>('#main-fire-only')!.click())
    expect(page.querySelector('#external')!.getAttribute('aria-checked')).toBe('false')
    expect(dateInput().value).toBe('2026-08-08')
  })

  it('la fecha escrita a mano gana a la del nombre hasta que se elige otro par', () => {
    show([official])
    choose(new File(['a'], `${niebla}True_color.jpg`), new File(['b'], `${niebla}SWIR.jpg`))
    const setDate = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!
    act(() => {
      setDate.call(dateInput(), '2026-08-09')
      dateInput().dispatchEvent(new Event('input', { bubbles: true }))
    })
    expect(dateInput().value).toBe('2026-08-09')
    expect(page.textContent).not.toContain('Del nombre del archivo')
    const mierla = '2026-07-21-00_00_2026-07-21-23_59_Sentinel-2_L2A_'
    choose(new File(['c'], `${mierla}True_color.jpg`), new File(['d'], `${mierla}SWIR.jpg`))
    expect(dateInput().value).toBe('2026-07-21')
    expect(page.textContent).toContain('Del nombre del archivo')
  })

  it('el plan B abre el resultado precalculado del mismo par aunque el formulario tenga otras opciones', async () => {
    // El vector de gallery/entries.test.ts: «abc» y «defg» sin escala ni datos externos, con fecha.
    const precomputed: GalleryEntry = {
      ...other,
      slug: 'sin-externos',
      id: '40966d31fa168fff',
      path: 'sin-externos/analysis.json',
      options: { ...official.options!, scale_m: null, main_fire_only: true, external_sources: [], date: '2026-07-24' },
    }
    // El formulario trae las opciones de un par oficial que es otro par.
    show([{ ...official, id: '0123456789abcdef' }, precomputed])
    choose(new File(['abc'], 'true_color.png'), new File(['defg'], 'swir.png'))
    await act(async () => button('Abrir el análisis ya hecho')?.click())
    await vi.waitFor(() => expect(opened).toEqual(['/results/sin-externos/analysis.json']))
  })
})
