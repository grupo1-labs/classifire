import { describe, expect, it } from 'vitest'

import { footprintBounds, footprintCenter, pixelToLonLat, tileAt, tileBox } from './mercator'

describe('el encuadre del mapa', () => {
  it('es la caja de las cuatro esquinas de la huella, aunque la imagen esté girada', () => {
    const corners: [number, number][] = [
      [-4.963, 40.6],
      [-4.05, 40.612],
      [-4.043, 40.15],
      [-4.95, 40.138],
    ]
    expect(footprintBounds(corners)).toEqual([
      [-4.963, 40.138],
      [-4.043, 40.612],
    ])
  })
})

describe('de píxeles de la imagen a lon/lat', () => {
  // Una imagen de 100 × 50 px, girada: cada esquina en su sitio.
  const corners: [number, number][] = [
    [-4, 40.5],
    [-3, 40.6],
    [-2.9, 40],
    [-3.9, 39.9],
  ]
  const toLonLat = pixelToLonLat(corners, { width: 100, height: 50 })

  it('las cuatro esquinas de la imagen van a las de la huella', () => {
    expect(toLonLat([0, 0])).toEqual([-4, 40.5])
    expect(toLonLat([100, 0])).toEqual([-3, 40.6])
    expect(toLonLat([100, 50])[0]).toBeCloseTo(-2.9)
    expect(toLonLat([100, 50])[1]).toBeCloseTo(40)
    expect(toLonLat([0, 50])).toEqual([-3.9, 39.9])
  })

  it('el centro de la imagen, al centro de la huella', () => {
    const [lon, lat] = toLonLat([50, 25])
    expect(lon).toBeCloseTo(-3.45)
    expect(lat).toBeCloseTo(40.25)
  })
})

describe('las teselas', () => {
  /** El centro de la huella de la Sierra Oeste del 24 jul. */
  const center: [number, number] = [-4.5002, 40.3748]

  it('el centro de la huella es el de su caja', () => {
    const corners: [number, number][] = [
      [-5, 40.6],
      [-4, 40.6],
      [-4, 40.2],
      [-5, 40.2],
    ]
    const [lon, lat] = footprintCenter(corners)
    expect(lon).toBeCloseTo(-4.5)
    expect(lat).toBeCloseTo(40.4)
  })

  it('la tesela de un punto es la de Web Mercator, como en el WMTS del IGN y en Terrain Tiles', () => {
    expect(tileAt(center, 10)).toEqual([10, 499, 386])
    expect(tileAt(center, 0)).toEqual([0, 0, 0])
  })

  it('la caja de una tesela la tiene a ella y a sus hijas, y a z0 es el mundo de Web Mercator', () => {
    const [west, south, east, north] = tileBox([10, 499, 386])
    expect(west <= center[0] && center[0] <= east && south <= center[1] && center[1] <= north).toBe(true)
    expect(east - west).toBeCloseTo(360 / 1024)
    expect(tileBox([11, 998, 772])[0]).toBeCloseTo(west)
    expect(tileBox([11, 998, 772])[3]).toBeCloseTo(north)
    const world = tileBox([0, 0, 0])
    expect(world[0]).toBe(-180)
    expect(world[2]).toBe(180)
    expect(world[3]).toBeCloseTo(85.0511, 4)
  })
})
