import { useLoader } from '@react-three/fiber'
import { useMemo } from 'react'
import { FileLoader, MathUtils } from 'three'
import { K, RELIEF, RELIEF_SCALE, SURROUNDINGS, SURROUNDINGS_FEATHER } from './coords'
import { feather } from './maps'

/** La altura del suelo en un punto (x, y) de la escena, en unidades de la escena. */
export type HeightAt = (x: number, y: number) => number

/**
 * El relieve como función de la posición: interpola entre las muestras del DEM, aplica la exageración
 * vertical y se funde con el globo (liso) en el mismo borde en que se funde la imagen del entorno.
 * `data` son las alturas en metros, fila a fila desde el norte.
 */
export function createRelief(data: Uint16Array): HeightAt {
  const { width, height } = RELIEF
  const west = SURROUNDINGS.center.x - SURROUNDINGS.width / 2
  const north = SURROUNDINGS.center.y + SURROUNDINGS.height / 2
  const sample = (col: number, row: number) =>
    data[MathUtils.clamp(row, 0, height - 1) * width + MathUtils.clamp(col, 0, width - 1)]!
  return (x, y) => {
    const u = (x - west) / SURROUNDINGS.width
    const v = (y - (north - SURROUNDINGS.height)) / SURROUNDINGS.height
    if (u <= 0 || u >= 1 || v <= 0 || v >= 1) return 0
    const fc = u * width - 0.5
    const fr = (1 - v) * height - 0.5
    const c0 = Math.floor(fc)
    const r0 = Math.floor(fr)
    const tx = fc - c0
    const ty = fr - r0
    const meters =
      (sample(c0, r0) * (1 - tx) + sample(c0 + 1, r0) * tx) * (1 - ty) +
      (sample(c0, r0 + 1) * (1 - tx) + sample(c0 + 1, r0 + 1) * tx) * ty
    return meters * K * RELIEF_SCALE * feather(u, v, SURROUNDINGS_FEATHER, SURROUNDINGS_FEATHER)
  }
}

/** El relieve cargado de `public/textures/relieve.bin` (suspende hasta tenerlo). */
export function useRelief(): HeightAt {
  const buffer = useLoader(FileLoader, '/textures/relieve.bin', (loader) => loader.setResponseType('arraybuffer')) as ArrayBuffer
  return useMemo(() => createRelief(new Uint16Array(buffer)), [buffer])
}
