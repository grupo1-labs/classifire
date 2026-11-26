/** El rótulo de una línea del mapa («2 km», «+6 h · 17:15»), dibujado en un lienzo: sin glifos de MapLibre, que
 *  necesitarían red. `iconoAnillo()` de la maqueta del cliente final. */
export function lineLabel(text: string): ImageData {
  const dpr = labelPixelRatio()
  const font = '500 10.5px "IBM Plex Mono"'
  const probe = document.createElement('canvas').getContext('2d')!
  probe.font = font
  const [w, h] = [Math.ceil(probe.measureText(text).width + 11), 17]
  const canvas = document.createElement('canvas')
  canvas.width = Math.ceil(w * dpr)
  canvas.height = Math.ceil(h * dpr)
  const x = canvas.getContext('2d')!
  x.scale(dpr, dpr)
  x.fillStyle = 'rgba(13, 15, 17, 0.82)'
  x.fillRect(0, 0, w, h)
  x.strokeStyle = 'rgba(232, 234, 236, 0.35)'
  x.strokeRect(0.5, 0.5, w - 1, h - 1)
  x.font = font
  x.fillStyle = '#e8eaec'
  x.textBaseline = 'middle'
  x.fillText(text, 5.5, h / 2 + 0.5)
  return x.getImageData(0, 0, canvas.width, canvas.height)
}

/** La densidad de los rótulos de lienzo: la de la pantalla, hasta 2. */
export const labelPixelRatio = () => Math.min(2, window.devicePixelRatio || 1)
