import { CanvasTexture, MathUtils } from 'three'

/**
 * Una máscara hecha a mano (0–1 por píxel), para `alphaMap`. `value` recibe las coordenadas de la
 * textura: u de 0 a 1 hacia la derecha y v de 0 a 1 hacia arriba.
 */
export function paintedMap(width: number, height: number, value: (u: number, v: number) => number): CanvasTexture {
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('Sin canvas 2D')
  const image = ctx.createImageData(width, height)
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const a = 255 * MathUtils.clamp(value((x + 0.5) / width, 1 - (y + 0.5) / height), 0, 1)
      image.data.set([a, a, a, 255], (y * width + x) * 4)
    }
  }
  ctx.putImageData(image, 0, 0)
  return new CanvasTexture(canvas)
}

/** 1 dentro y 0 en el borde, con una rampa de `wu` y `wv` (fracción del lado): funde un recorte con lo que tiene debajo. */
export function feather(u: number, v: number, wu: number, wv: number): number {
  const ramp = (x: number, w: number) => MathUtils.clamp(x / w, 0, 1)
  return ramp(u, wu) * ramp(1 - u, wu) * ramp(v, wv) * ramp(1 - v, wv)
}
