import { describe, expect, it } from 'vitest'

import { assignPair, assignUpload } from './assign'

// La hora del archivo, fija: un `File` toma la de su creación, y dos creados seguidos con la máquina cargada no
// serían iguales.
const file = (name: string) => new File([name], name, { type: 'image/png', lastModified: 0 })
const names = (pair: { trueColor?: File; swir?: File }) => [pair.trueColor?.name, pair.swir?.name]

// Los nombres que pone Copernicus Browser al exportar: las fechas, el satélite y la capa.
const CB_TC = '2026-07-24-00_00_2026-07-24-23_59_Sentinel-2_L2A_True_color.png'
const CB_SWIR = '2026-07-24-00_00_2026-07-24-23_59_Sentinel-2_L2A_SWIR.png'

describe('cada archivo se asigna por su nombre', () => {
  it('con los nombres de Copernicus Browser, en cualquier orden', () => {
    expect(names(assignPair([file(CB_SWIR), file(CB_TC)]))).toEqual([CB_TC, CB_SWIR])
    expect(names(assignPair([file(CB_TC), file(CB_SWIR)]))).toEqual([CB_TC, CB_SWIR])
  })

  it('true color, truecolor o tc, en mayúsculas o minúsculas', () => {
    for (const tc of ['TrueColor.jpg', 'true color.png', 'escena_TC.png', 'tc-24jul.png', 'True-Colour.png']) {
      expect(names(assignPair([file('x_swir.png'), file(tc)]))).toEqual([tc, 'x_swir.png'])
    }
  })

  it('basta con que uno lo diga: el otro va al hueco que queda', () => {
    expect(names(assignPair([file('swir.png'), file('imagen.png')]))).toEqual(['imagen.png', 'swir.png'])
    expect(names(assignPair([file('a.png'), file('b_tc.png')]))).toEqual(['b_tc.png', 'a.png'])
  })

  it('si el nombre no dice nada, el primero va a True Color', () => {
    expect(names(assignPair([file('imagen1.png'), file('imagen2.png')]))).toEqual(['imagen1.png', 'imagen2.png'])
  })

  it('"tc" dentro de otra palabra no cuenta', () => {
    expect(names(assignPair([file('match.png'), file('etcetera.png')]))).toEqual(['match.png', 'etcetera.png'])
  })

  it('un solo archivo va a su hueco por el nombre, y sin nombre al primero libre', () => {
    expect(names(assignPair([file(CB_SWIR)]))).toEqual([undefined, CB_SWIR])
    expect(names(assignPair([file('a.png')]))).toEqual(['a.png', undefined])
    expect(names(assignPair([file('a.png')], { trueColor: file('tc.png') }))).toEqual(['tc.png', 'a.png'])
    expect(names(assignPair([file(CB_TC)], { swir: file('b.png') }))).toEqual([CB_TC, 'b.png'])
  })
})

describe('las bandas en bruto (escenario 3) van aparte del par', () => {
  const tif = (name: string) => new File([name], name, { type: 'image/tiff', lastModified: 0 })

  it('un GeoTIFF multibanda, los JP2 del .SAFE o más de dos TIFF son bandas', () => {
    expect(assignUpload([tif('bandas.tif')])).toEqual({ bands: [tif('bandas.tif')] })
    const safe = ['T30TVK_20260724T105629_B04_10m.jp2', 'T30TVK_20260724T105629_B12_20m.jp2'].map(tif)
    expect(assignUpload(safe).bands?.map((f) => f.name)).toEqual(safe.map((f) => f.name))
    const three = ['red.tif', 'nir08.tif', 'swir22.tif'].map(tif)
    expect(assignUpload(three).bands).toHaveLength(3)
  })

  it('las que se van soltando se suman, sin repetir el mismo nombre', () => {
    const first = assignUpload([tif('B04.tif'), tif('B03.tif'), tif('B02.tif')])
    const second = assignUpload([tif('B12.tif'), tif('B04.tif')], first)
    expect(second.bands?.map((f) => f.name)).toEqual(['B04.tif', 'B03.tif', 'B02.tif', 'B12.tif'])
  })

  it('un par GeoTIFF con su papel en el nombre sigue siendo un par, y una imagen deja las bandas', () => {
    expect(names(assignUpload([tif('swir.tif'), tif('true_color.tif')]))).toEqual(['true_color.tif', 'swir.tif'])
    const back = assignUpload([file(CB_TC)], { bands: [tif('bandas.tif')] })
    expect(back.bands).toBeUndefined()
    expect(back.trueColor?.name).toBe(CB_TC)
  })
})
