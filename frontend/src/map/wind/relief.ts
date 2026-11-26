import type { Map as MapLibreMap, RasterDEMTileSource } from 'maplibre-gl'

import type { LonLatBox } from '../mercator'
import { reliefTile, TERRAIN_SOURCE } from '../terrain'
import { mercX, mercY } from './projection'

// La altura del relieve para el viento a 10 m, de las teselas Terrarium de z10 de la fuente del relieve del
// mapa: las de la vista 3D, del PMTiles sin conexión o en línea. Se cargan una vez por malla del viento. Preguntársela a
// MapLibre partícula a partícula (`queryTerrainElevation`) costaba ~2 ms por fotograma en la maqueta.

/** El zoom de las teselas: a 40° de latitud, de ~30 km de lado y ~120 m por píxel. */
const ZOOM = 10
const SIZE = 256

/** Una tesela de alturas: 256 × 256 metros, fila a fila de norte a sur; null si no la hay. */
export type HeightTileLoader = (z: number, x: number, y: number) => Promise<Float32Array | null>

/** Los metros de cada píxel de una tesela Terrarium (RGBA): R·256 + G + B/256 − 32.768. */
export function decodeTerrarium(rgba: ArrayLike<number>): Float32Array {
  const heights = new Float32Array(rgba.length / 4)
  for (let i = 0; i < heights.length; i++)
    heights[i] = rgba[i * 4]! * 256 + rgba[i * 4 + 1]! + rgba[i * 4 + 2]! / 256 - 32768
  return heights
}

/** Las teselas de una caja, fila a fila: de (x0, y0), nx × ny. */
interface TileSet {
  x0: number
  y0: number
  nx: number
  ny: number
  tiles: (Float32Array | null)[]
}

/** Los metros del píxel (px, py) de la cuadrícula de píxeles de z10; 0 fuera de las teselas. */
function sample(set: TileSet, px: number, py: number): number {
  const tx = (px >> 8) - set.x0
  const ty = (py >> 8) - set.y0
  if (tx < 0 || ty < 0 || tx >= set.nx || ty >= set.ny) return 0
  const tile = set.tiles[ty * set.nx + tx]
  return tile ? tile[(py & 255) * SIZE + (px & 255)]! : 0
}

/** Las alturas del relieve en la caja de la malla del viento. */
export class ReliefHeights {
  private readonly loadTile: HeightTileLoader
  private set: TileSet | null = null
  /** Las teselas que se cargan o ya están. */
  private wanted = ''

  constructor(loadTile: HeightTileLoader) {
    this.loadTile = loadTile
  }

  /** Carga las teselas de la caja (en lon/lat); mientras, siguen las de antes. Si ya las tiene, nada. */
  async load([west, south, east, north]: LonLatBox): Promise<void> {
    const n = 2 ** ZOOM
    const [x0, x1] = [Math.floor(mercX(west) * n), Math.floor(mercX(east) * n)]
    const [y0, y1] = [Math.floor(mercY(north) * n), Math.floor(mercY(south) * n)]
    const key = `${x0}/${y0}/${x1}/${y1}`
    if (key === this.wanted) return
    this.wanted = key
    const [nx, ny] = [x1 - x0 + 1, y1 - y0 + 1]
    const tiles = await Promise.all(
      Array.from({ length: nx * ny }, (_, i) =>
        this.loadTile(ZOOM, x0 + (i % nx), y0 + Math.floor(i / nx)).catch(() => null),
      ),
    )
    if (this.wanted === key) this.set = { x0, y0, nx, ny, tiles }
  }

  /** Los metros del relieve en un punto de Mercator, sin exagerar, entre los cuatro píxeles de alrededor; 0 donde no
   *  hay tesela. */
  heightAt = (x: number, y: number): number => {
    const set = this.set
    if (!set) return 0
    const n = SIZE * 2 ** ZOOM
    const px = x * n - 0.5
    const py = y * n - 0.5
    const ix = Math.floor(px)
    const iy = Math.floor(py)
    const fx = px - ix
    const fy = py - iy
    const top = sample(set, ix, iy) * (1 - fx) + sample(set, ix + 1, iy) * fx
    const bottom = sample(set, ix, iy + 1) * (1 - fx) + sample(set, ix + 1, iy + 1) * fx
    return top * (1 - fy) + bottom * fy
  }
}

/** Las teselas de alturas de la fuente del relieve del mapa: del PMTiles sin conexión, por su protocolo
 *  (`reliefTile`), o de la red. Sin la fuente o sin la tesela, null. */
export function terrainTiles(map: MapLibreMap): HeightTileLoader {
  return async (z, x, y) => {
    const template = map.getSource<RasterDEMTileSource>(TERRAIN_SOURCE)?.tiles?.[0]
    if (!template) return null
    const url = template.replace('{z}', String(z)).replace('{x}', String(x)).replace('{y}', String(y))
    let bytes: Blob
    if (/^https?:/.test(url)) {
      const response = await fetch(url)
      if (!response.ok) return null
      bytes = await response.blob()
    } else bytes = new Blob([(await reliefTile({ url }, new AbortController())).data])
    // Sin conversión de color ni alfa premultiplicado: los niveles, tal cual.
    const bitmap = await createImageBitmap(bytes, { premultiplyAlpha: 'none', colorSpaceConversion: 'none' })
    const context = new OffscreenCanvas(SIZE, SIZE).getContext('2d', { willReadFrequently: true })
    if (!context) return null
    context.drawImage(bitmap, 0, 0)
    bitmap.close()
    return decodeTerrarium(context.getImageData(0, 0, SIZE, SIZE).data)
  }
}
