import type { RasterDEMSourceSpecification, SkySpecification, StyleSpecification } from 'maplibre-gl'
import { describe, expect, it } from 'vitest'

import { secondStyle } from './secondMap'

/** El estilo de un fondo, como lo da `styleFor`: el suelo y la imagen del lado. */
const SWIR: StyleSpecification = {
  version: 8,
  sources: { swir: { type: 'image', url: '/results/x/map_swir.webp', coordinates: [[0, 1], [1, 1], [1, 0], [0, 0]] } },
  layers: [
    { id: 'background', type: 'background', paint: { 'background-color': '#3d434a' } },
    { id: 'swir', type: 'raster', source: 'swir' },
  ],
}
const DEM: RasterDEMSourceSpecification = {
  type: 'raster-dem',
  tiles: ['relief:///api/terrain.pmtiles/{z}/{x}/{y}'],
  encoding: 'terrarium',
  tileSize: 256,
}
const SKY: SkySpecification = { 'sky-color': 'rgba(0, 0, 0, 0)', 'fog-color': '#3d434a' }

describe('el estilo del segundo mapa', () => {
  it('en 3D: el fondo de su lado con el relieve y el cielo del mapa principal', () => {
    expect(
      secondStyle(SWIR, {
        dem: { id: 'terrain', source: DEM },
        terrain: { source: 'terrain', exaggeration: 2.5 },
        sky: SKY,
      }),
    ).toEqual({
      version: 8,
      sources: { swir: SWIR.sources.swir, terrain: DEM },
      layers: SWIR.layers,
      terrain: { source: 'terrain', exaggeration: 2.5 },
      sky: SKY,
    })
  })

  it('en 2D: la fuente del relieve, lista para cuando se incline, sin el relieve puesto', () => {
    const style = secondStyle(SWIR, { dem: { id: 'terrain', source: DEM }, terrain: null, sky: SKY })
    expect(style.sources.terrain).toEqual(DEM)
    expect(style).not.toHaveProperty('terrain')
  })

  it('sin relieve en el mapa principal, el fondo de su lado y el cielo', () => {
    expect(secondStyle(SWIR, { dem: null, terrain: null, sky: SKY })).toEqual({ ...SWIR, sky: SKY })
  })
})
