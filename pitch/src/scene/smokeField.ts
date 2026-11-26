import { useTexture } from '@react-three/drei'
import { useMemo } from 'react'
import {
  CanvasTexture,
  ClampToEdgeWrapping,
  DataTexture,
  DataUtils,
  HalfFloatType,
  LinearFilter,
  MathUtils,
  NoColorSpace,
  RedFormat,
  RGBAFormat,
  type Texture,
} from 'three'
import { SCENE, curvatureDrop } from './coords'
import { flameLines } from './flames'
import type { PlumeTextures } from './plume'
import { useRelief } from './relief'
import { PLUME, SMOKE_BOX, activeFire, fireMask, plumeField, plumeSources } from './smokeVolume'

/** La rejilla del penacho: celdas de unos 340 m en toda la caja del humo. */
const GRID = [326, 424] as const

/** La altura del suelo que guarda la textura de 8 bits: de 0 a 64 unidades, de 25 en 25 (el suelo llega a 59,5). */
const GROUND_RANGE = 64

/** Lo que necesitan el humo (`Smoke`) y el suelo (la sombra y las llamas). */
export interface SmokeField extends PlumeTextures {
  /** Las llamas sobre los frentes activos, con las coordenadas de la imagen de la escena (máscara 0–1). */
  flames: Texture
}

type Picture = CanvasImageSource & { width: number; height: number }

const BOX_WIDTH = SMOKE_BOX.max.x - SMOKE_BOX.min.x
const BOX_HEIGHT = SMOKE_BOX.max.y - SMOKE_BOX.min.y

function canvas2d(width: number, height: number) {
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  if (!ctx) throw new Error('Sin canvas 2D')
  // al reducir, la media por zonas: el muestreo simple se saltaría frentes de 1–2 píxeles
  ctx.imageSmoothingQuality = 'high'
  return { canvas, ctx }
}

/** Los píxeles RGBA de lo que pinta `draw` en un lienzo de ese tamaño (fila 0 = norte). */
function pixels(draw: (ctx: CanvasRenderingContext2D) => void, width: number, height: number): Uint8ClampedArray {
  const { ctx } = canvas2d(width, height)
  draw(ctx)
  return ctx.getImageData(0, 0, width, height).data
}

/** De los píxeles de una imagen (fila 0 = norte) a una rejilla (fila 0 = sur): `value` recibe el índice RGBA del píxel. */
function toGrid(width: number, height: number, value: (at: number) => number): Float32Array {
  const grid = new Float32Array(width * height)
  for (let j = 0; j < height; j++) {
    for (let i = 0; i < width; i++) grid[i + width * j] = value(4 * (i + width * (height - 1 - j)))
  }
  return grid
}

/** La máscara de fuego del SWIR de la escena, a su resolución (fila 0 = norte), en un lienzo. */
function fireCanvas(swir: Picture): HTMLCanvasElement {
  const { canvas, ctx } = canvas2d(swir.width, swir.height)
  ctx.drawImage(swir, 0, 0)
  const image = ctx.getImageData(0, 0, swir.width, swir.height)
  const { data } = image
  for (let at = 0; at < data.length; at += 4) {
    const f = 255 * fireMask(data[at]! / 255, data[at + 1]! / 255, data[at + 2]! / 255)
    data[at] = data[at + 1] = data[at + 2] = f
    data[at + 3] = 255
  }
  ctx.putImageData(image, 0, 0)
  return canvas
}

/**
 * El fuego en la rejilla de la caja: la máscara se calcula a resolución completa y luego se reduce,
 * para que un frente fino no se diluya al promediar los colores. Fuera de la escena no hay fuegos: lo
 * que sale en el entorno son tejados y suelos.
 */
function fireGrid(fire: HTMLCanvasElement): Float32Array {
  const [nx, ny] = GRID
  const dx = ((-SCENE.width / 2 - SMOKE_BOX.min.x) / BOX_WIDTH) * nx
  const dy = ((SMOKE_BOX.max.y - SCENE.height / 2) / BOX_HEIGHT) * ny
  const grid = pixels((ctx) => ctx.drawImage(fire, dx, dy, (SCENE.width / BOX_WIDTH) * nx, (SCENE.height / BOX_HEIGHT) * ny), nx, ny)
  return toGrid(nx, ny, (at) => grid[at]! / 255)
}

/**
 * Las llamas, a la resolución de la imagen de la escena: el borde de lo que arde (`flameLines`), solo
 * sobre los frentes activos (`source`, en la rejilla), con un suavizado de un píxel.
 */
function flameTexture(fire: HTMLCanvasElement, source: Float32Array): Texture {
  const [nx, ny] = GRID
  const { width, height } = fire
  const firePixels = fire.getContext('2d')?.getImageData(0, 0, width, height).data
  if (!firePixels) throw new Error('Sin canvas 2D')
  const mask = new Float32Array(width * height)
  const gate = new Float32Array(width * height)
  for (let py = 0; py < height; py++) {
    const y = SCENE.height / 2 - ((py + 0.5) / height) * SCENE.height
    const j = Math.min(ny - 1, Math.max(0, Math.floor(((y - SMOKE_BOX.min.y) / BOX_HEIGHT) * ny)))
    for (let px = 0; px < width; px++) {
      const x = -SCENE.width / 2 + ((px + 0.5) / width) * SCENE.width
      const i = Math.min(nx - 1, Math.max(0, Math.floor(((x - SMOKE_BOX.min.x) / BOX_WIDTH) * nx)))
      const n = px + width * py
      mask[n] = firePixels[4 * n]! / 255
      // solo en el centro de la banda de los frentes: fuera quedan puntos de fuego sueltos
      gate[n] = MathUtils.smoothstep(source[i + nx * j]!, 0.5, 0.85)
    }
  }
  const lines = flameLines(mask, gate, width, height)
  const { canvas: sharp, ctx: sharpCtx } = canvas2d(width, height)
  const image = sharpCtx.createImageData(width, height)
  for (let n = 0; n < lines.length; n++) {
    const v = 255 * lines[n]!
    image.data[4 * n] = image.data[4 * n + 1] = image.data[4 * n + 2] = v
    image.data[4 * n + 3] = 255
  }
  sharpCtx.putImageData(image, 0, 0)
  const { canvas, ctx } = canvas2d(width, height)
  ctx.filter = 'blur(0.6px)'
  ctx.drawImage(sharp, 0, 0)
  const texture = new CanvasTexture(canvas)
  texture.colorSpace = NoColorSpace
  return texture
}

/** Una rejilla (fila 0 = sur) como textura 2D con filtro lineal: en bytes o, si es Uint16Array, en media precisión. */
function gridTexture(data: Uint8Array | Uint16Array, format: typeof RedFormat | typeof RGBAFormat = RedFormat): DataTexture {
  const [nx, ny] = GRID
  const texture = new DataTexture(data, nx, ny, format)
  if (data instanceof Uint16Array) texture.type = HalfFloatType
  texture.minFilter = texture.magFilter = LinearFilter
  texture.wrapS = texture.wrapT = ClampToEdgeWrapping
  texture.unpackAlignment = 1
  texture.needsUpdate = true
  return texture
}

/** Una imagen del humo, lineal: sin decodificar como sRGB. */
function linear(texture: Texture): Texture {
  const copy = texture.clone()
  copy.colorSpace = NoColorSpace
  copy.needsUpdate = true
  return copy
}

/**
 * El penacho del 26 jul, montado una vez al cargar: de dónde sale el humo (los frentes activos del
 * SWIR), cuánto llega a cada punto y a qué distancia de su fuego (`plumeField`), la altura del suelo
 * y las llamas. La forma, el detalle y la luz los pone el shader.
 */
export function useSmokeField(): SmokeField {
  // las texturas sueltas: el objeto que devuelve useTexture({...}) es nuevo en cada render, y el penacho
  // se rehace entero si cambia (segundos de CPU y cientos de MB que vuelven a la gráfica)
  const { alpha, swir } = useTexture({ alpha: '/textures/humo-26jul-alfa.jpg', swir: '/textures/escena-swir-2048.jpg' })
  const heightAt = useRelief()
  return useMemo(() => {
    const [nx, ny] = GRID
    const cell = [BOX_WIDTH / nx, BOX_HEIGHT / ny] as const
    const alphaImage = alpha.image as Picture

    // solo echa humo el fuego que tiene humo al lado en la imagen (las cicatrices viejas también salen rojas en el SWIR)
    const alphaSmall = pixels((ctx) => ctx.drawImage(alphaImage, 0, 0, nx, ny), nx, ny)
    const smoke = toGrid(nx, ny, (at) => alphaSmall[at]! / 255)
    const fire = fireCanvas(swir.image as Picture)
    const active = activeFire(fireGrid(fire), smoke, nx, ny, cell)
    const { source, intensity } = plumeSources(active, nx, ny, cell)
    // suavizado de lado en ~1 km (3 celdas)
    const field = plumeField(source, intensity, nx, ny, cell, PLUME.length, 3)

    const plume = new Uint16Array(4 * nx * ny)
    const ground = new Uint8Array(nx * ny)
    for (let j = 0; j < ny; j++) {
      const y = SMOKE_BOX.min.y + (j + 0.5) * cell[1]
      for (let i = 0; i < nx; i++) {
        const x = SMOKE_BOX.min.x + (i + 0.5) * cell[0]
        const n = i + nx * j
        plume[4 * n] = DataUtils.toHalfFloat(field.strength[n]!)
        plume[4 * n + 1] = DataUtils.toHalfFloat(field.distance[n]!)
        plume[4 * n + 2] = DataUtils.toHalfFloat(field.intensity[n]!)
        // la altura del suelo como la de su malla: el relieve, 150 m por encima y con la curvatura de la Tierra
        const z = heightAt(x, y) + 1.5 - curvatureDrop(x, y)
        ground[n] = Math.round((255 * Math.min(GROUND_RANGE, Math.max(0, z))) / GROUND_RANGE)
      }
    }
    return {
      plume: gridTexture(plume, RGBAFormat),
      ground: gridTexture(ground),
      groundRange: GROUND_RANGE,
      imageSmoke: linear(alpha),
      flames: flameTexture(fire, source),
    }
  }, [alpha, swir, heightAt])
}
