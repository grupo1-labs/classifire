import { afterEach, describe, expect, it, vi } from 'vitest'

import { createAnalysis, createBandsAnalysis, errorMessage, isAbort, liveAnalysisUrl, resolveAsset } from './client'

describe('resolveAsset', () => {
  it('resuelve las rutas relativas contra la carpeta del análisis en directo', () => {
    expect(resolveAsset(liveAnalysisUrl('abc'), 'true_color.png')).toBe('/api/analyses/abc/true_color.png')
  })

  it('resuelve igual en un resultado precalculado', () => {
    expect(resolveAsset('/results/24jul/analysis.json', 'swir.png')).toBe('/results/24jul/swir.png')
  })
})

describe('errorMessage', () => {
  it('devuelve el texto de un 422 propio', async () => {
    const r = new Response(JSON.stringify({ detail: 'La True Color (x.jpg) llegó en JPEG.' }), { status: 422 })
    expect(await errorMessage(r)).toContain('JPEG')
  })

  it('hace legible un 422 de validación de FastAPI', async () => {
    const detail = [{ loc: ['body', 'scale_m'], msg: 'Input should be greater than 0' }]
    expect(await errorMessage(new Response(JSON.stringify({ detail }), { status: 422 }))).toContain('scale_m')
  })
})

describe('createAnalysis cancelado (el plan B descarta el análisis en directo)', () => {
  afterEach(() => vi.unstubAllGlobals())

  const file = (name: string) => new File(['x'], name)

  it('si se cancela mientras la API responde, no devuelve el análisis aunque la respuesta llegue', async () => {
    const controller = new AbortController()
    let respond!: (r: Response) => void
    // Una API que responde tarde y no mira la señal: la respuesta llega igual después de cancelar.
    vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>((resolve) => (respond = resolve))))
    const pending = createAnalysis(file('tc.png'), file('sw.png'), undefined, [], controller.signal)
    controller.abort()
    respond(new Response(JSON.stringify({ id: 'abc' })))
    const error = await pending.catch((e: unknown) => e)
    expect(isAbort(error)).toBe(true)
  })

  it('pasa la señal a fetch, que corta el envío', async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ id: 'abc' })))
    vi.stubGlobal('fetch', fetchMock)
    const controller = new AbortController()
    expect((await createAnalysis(file('tc.png'), file('sw.png'), 20, [], controller.signal)).url).toBe(
      '/api/analyses/abc/analysis.json',
    )
    expect(fetchMock).toHaveBeenCalledWith('/api/analyses', expect.objectContaining({ signal: controller.signal }))
  })

  it('un error de verdad no es una cancelación', () => {
    expect(isAbort(new Error('La API respondió 500.'))).toBe(false)
  })
})

describe('createBandsAnalysis', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('manda cada banda en un campo files, sin el par', async () => {
    const fetchMock = vi.fn<typeof fetch>(async () => new Response(JSON.stringify({ id: 'abc' })))
    vi.stubGlobal('fetch', fetchMock)
    const bands = ['B04.tif', 'B12.tif'].map((name) => new File(['x'], name))
    const loaded = await createBandsAnalysis(bands, undefined, [['window', 'px:0,0,10,10']])
    expect(loaded.url).toBe('/api/analyses/abc/analysis.json')
    const form = fetchMock.mock.calls.at(0)?.[1]?.body as FormData
    expect((form.getAll('files') as File[]).map((f) => f.name)).toEqual(['B04.tif', 'B12.tif'])
    expect(form.has('true_color')).toBe(false)
    expect(form.get('window')).toBe('px:0,0,10,10')
  })
})
