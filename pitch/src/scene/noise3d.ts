import { Data3DTexture, LinearFilter, RedFormat, RepeatWrapping, RGBAFormat, UnsignedByteType } from 'three'

// Ruido 3D que se repite sin costura, hecho al cargar con semilla fija: sale siempre igual.

/** Generador pseudoaleatorio con semilla (mulberry32). */
export function random(seed: number): () => number {
  let state = seed >>> 0
  return () => {
    state = (state + 0x6d2b79f5) >>> 0
    let t = state
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

/**
 * Ruido celular (Worley) 3D de `size`³ vóxeles con `cells` celdas por lado, invertido: 1 en el punto
 * de cada celda y 0 lejos de todos, como bolas. Con él, el humo hace los bultos de una columna de
 * convección. Se repite sin costura: las celdas de los bordes miran a las del lado contrario.
 */
export function worley(size: number, cells: number, seed: number): Float32Array {
  const rand = random(seed)
  const points = new Float32Array(cells ** 3 * 3)
  for (let i = 0; i < points.length; i++) points[i] = rand()
  const out = new Float32Array(size ** 3)
  const wrap = (c: number) => ((c % cells) + cells) % cells
  for (let z = 0; z < size; z++) {
    const pz = ((z + 0.5) / size) * cells
    for (let y = 0; y < size; y++) {
      const py = ((y + 0.5) / size) * cells
      for (let x = 0; x < size; x++) {
        const px = ((x + 0.5) / size) * cells
        const cx = Math.floor(px)
        const cy = Math.floor(py)
        const cz = Math.floor(pz)
        let nearest = Infinity
        for (let dz = -1; dz <= 1; dz++) {
          for (let dy = -1; dy <= 1; dy++) {
            for (let dx = -1; dx <= 1; dx++) {
              const k = 3 * (wrap(cx + dx) + cells * (wrap(cy + dy) + cells * wrap(cz + dz)))
              const fx = cx + dx + points[k]! - px
              const fy = cy + dy + points[k + 1]! - py
              const fz = cz + dz + points[k + 2]! - pz
              nearest = Math.min(nearest, fx * fx + fy * fy + fz * fz)
            }
          }
        }
        out[x + size * (y + size * z)] = Math.max(0, 1 - Math.sqrt(nearest))
      }
    }
  }
  return out
}

function texture3d(data: Uint8Array, size: number, rgba: boolean): Data3DTexture {
  const texture = new Data3DTexture(data, size, size, size)
  texture.format = rgba ? RGBAFormat : RedFormat
  texture.type = UnsignedByteType
  texture.minFilter = texture.magFilter = LinearFilter
  texture.wrapS = texture.wrapT = texture.wrapR = RepeatWrapping
  texture.unpackAlignment = 1
  texture.needsUpdate = true
  return texture
}

/** Tres octavas de ruido celular en R, G y B (4, 8 y 16 celdas por lado), para los bultos y su detalle. */
export function worleyTexture(size = 48): Data3DTexture {
  const octaves = [worley(size, 4, 11), worley(size, 8, 23), worley(size, 16, 37)]
  const data = new Uint8Array(4 * size ** 3)
  for (let i = 0; i < size ** 3; i++) {
    for (let o = 0; o < 3; o++) data[4 * i + o] = Math.round(255 * octaves[o]![i]!)
    data[4 * i + 3] = 255
  }
  return texture3d(data, size, true)
}

/** Ruido de valor de 32³: un valor al azar por vóxel, suavizado en el shader. Para estrías, jirones y deformar el espacio. */
export function valueNoiseTexture(): Data3DTexture {
  const size = 32
  const rand = random(0x2f6b9a1)
  const data = new Uint8Array(size ** 3)
  for (let i = 0; i < data.length; i++) data[i] = Math.floor(256 * rand())
  return texture3d(data, size, false)
}
