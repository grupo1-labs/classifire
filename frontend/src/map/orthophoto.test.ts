// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'

import { correctTile, IGN_TILES, orthoTile, orthoTiles, orthoTileUrl, type OrthoZone, type ToneField } from './orthophoto'

/** La zona de la Sierra Oeste de `frontend/public/fondo/zonas.json`, con su plantilla ya absoluta. */
const ZONE: OrthoZone = {
  zona: 'sierra-oeste-2026',
  tiles: ['https://web.test/fondo/sierra-oeste-2026/{z}/{x}/{y}.webp'],
  minzoom: 9,
  maxzoom: 13,
  bounds: [-5.10329, 40.03322, -3.89671, 40.71678],
}
/** Una tesela de z13 dentro de la zona (−4,35° y 40,3°) y otra fuera, al este de Guadalajara (−2,07° y 40,6°). */
const INSIDE_Z13: [number, number] = [3997, 3092]
const OUTSIDE_Z13: [number, number] = [4049, 3082]

const fill = (template: string, z: number, x: number, y: number) =>
  template.replace('{z}', String(z)).replace('{x}', String(x)).replace('{y}', String(y))

/** Un campo de corrección de 2 × 1 teselas de z14 desde la (100, 200), de 32 px por tesela, como lo escribe el
 *  script: la de la izquierda, +0,1 (un 10,5 % más clara); la de la derecha, sin corrección (128). */
function field(): ToneField {
  const width = 64
  const height = 32
  const data = new Uint8ClampedArray(width * height * 4)
  for (let i = 0; i < width * height; i++) {
    const code = i % width < 32 ? 128 + 20 : 128
    data.set([code, code, code, 255], i * 4)
  }
  return { data, width, height, z: 14, x0: 100, y0: 200, px: 32, scale: 0.005 }
}

/** Una tesela gris de 256 × 256 px, RGBA. */
function gray(value = 100): Uint8ClampedArray {
  const rgba = new Uint8ClampedArray(256 * 256 * 4)
  for (let i = 0; i < 256 * 256; i++) rgba.set([value, value, value, 255], i * 4)
  return rgba
}

const at = (rgba: Uint8ClampedArray, row: number, col: number) => Array.from(rgba.slice((row * 256 + col) * 4, (row * 256 + col) * 4 + 4))

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('la ortofoto de la URL pública en una sola fuente', () => {
  it('hasta z13, la tesela propia de la zona; desde z14, la del IGN; fuera de la zona o de sus zooms, ninguna', () => {
    expect(orthoTileUrl(ZONE, 13, ...INSIDE_Z13)).toBe(fill(ZONE.tiles[0]!, 13, ...INSIDE_Z13))
    expect(orthoTileUrl(ZONE, 14, 7994, 6184)).toBe(fill(IGN_TILES, 14, 7994, 6184))
    expect(orthoTileUrl(ZONE, 17, 63952, 49472)).toBe(fill(IGN_TILES, 17, 63952, 49472))
    expect(orthoTileUrl(ZONE, 13, ...OUTSIDE_Z13)).toBeNull()
    expect(orthoTileUrl(ZONE, 8, 249, 193)).toBeNull()
  })

  it('una tesela de z14 se corrige con su trozo del campo, con la cuenta del script: (v + 8) · e^c − 8', () => {
    const left = gray()
    correctTile(left, 256, [14, 100, 200], field())
    expect(at(left, 128, 100)).toEqual([111, 111, 111, 255]) // (100 + 8) · e^0,1 − 8 = 111,4
    expect(at(left, 0, 0)).toEqual([111, 111, 111, 255])
    // Hacia el borde con la de la derecha, el campo pasa de una a otra en el último píxel del campo (8 px de tesela).
    expect(at(left, 128, 255)[0]).toBeGreaterThan(100)
    expect(at(left, 128, 255)[0]).toBeLessThan(111)

    const right = gray()
    correctTile(right, 256, [14, 101, 200], field())
    expect(at(right, 128, 128)).toEqual([100, 100, 100, 255])
  })

  it('de más cerca, su parte de la tesela del campo; fuera del campo, la corrección de su borde', () => {
    const closer = gray()
    correctTile(closer, 256, [15, 200, 400], field()) // la cuarta parte de arriba a la izquierda de la (100, 200)
    expect(at(closer, 0, 0)).toEqual([111, 111, 111, 255])
    expect(at(closer, 255, 255)).toEqual([111, 111, 111, 255])

    const west = gray()
    correctTile(west, 256, [14, 99, 200], field()) // a la izquierda del campo: la de su columna de la izquierda
    expect(at(west, 128, 128)).toEqual([111, 111, 111, 255])
  })
})

describe('el protocolo orto://', () => {
  /** La red: la web da sus teselas (o 404 en `missing`) y el IGN, las suyas (o el estado `ign`). */
  function network({ ign = 200, missing = false }: { ign?: number; missing?: boolean } = {}) {
    const fetch = vi.fn(async (input: RequestInfo | URL): Promise<Response> => {
      const url = String(input)
      if (url.startsWith('https://web.test/fondo/')) {
        if (missing) return new Response('Not found', { status: 404 })
        return new Response(new Uint8Array([1, 2, 3]), { headers: { 'Content-Type': 'image/webp' } })
      }
      if (url.startsWith('https://www.ign.es/')) {
        if (ign !== 200) return new Response('El servicio no está disponible.', { status: ign })
        return new Response(new Uint8Array([0xff, 0xd8, 0xff, 0xd9]), { headers: { 'Content-Type': 'image/jpeg' } })
      }
      throw new Error(`Petición inesperada: ${url}`)
    })
    vi.stubGlobal('fetch', fetch)
    return fetch
  }
  const request = (z: number, x: number, y: number) =>
    orthoTile({ url: `orto://sierra-oeste-2026/${z}/${x}/${y}` }, new AbortController())
  const bytes = async (response: Promise<{ data: unknown }>) => Array.from(new Uint8Array((await response).data as ArrayBuffer))

  it('da la plantilla de la zona, y sus teselas: hasta z13 de la web, desde z14 del IGN', async () => {
    const fetch = network()
    expect(orthoTiles(ZONE)).toBe('orto://sierra-oeste-2026/{z}/{x}/{y}')

    expect(await bytes(request(13, ...INSIDE_Z13))).toEqual([1, 2, 3])
    expect(await bytes(request(15, 15988, 12368))).toEqual([0xff, 0xd8, 0xff, 0xd9])
    expect(fetch.mock.calls.map(([input]) => String(input))).toEqual([
      fill(ZONE.tiles[0]!, 13, ...INSIDE_Z13),
      fill(IGN_TILES, 15, 15988, 12368),
    ])
  })

  it('fuera de la zona, o si la web no tiene la tesela, vacía y sin error: MapLibre la deja sin pintar', async () => {
    const fetch = network({ missing: true })
    orthoTiles(ZONE)

    expect(await bytes(request(13, ...OUTSIDE_Z13))).toEqual([])
    expect(fetch).toHaveBeenCalledTimes(0)
    expect(await bytes(request(13, ...INSIDE_Z13))).toEqual([])
  })

  it('si el IGN falla, la tesela falla', async () => {
    network({ ign: 503 })
    orthoTiles(ZONE)

    await expect(request(15, 15988, 12368)).rejects.toThrow('503')
  })

  it('sin poder leer la corrección (aquí, sin createImageBitmap), la tesela del IGN va tal cual', async () => {
    network()
    orthoTiles({
      ...ZONE,
      correccion: {
        imagen: 'https://web.test/fondo/sierra-oeste-2026/correccion.webp',
        z: 14,
        x0: 7963,
        y0: 6170,
        px: 32,
        escala: 0.005,
      },
    })

    expect(await bytes(request(15, 15988, 12368))).toEqual([0xff, 0xd8, 0xff, 0xd9])
  })
})
