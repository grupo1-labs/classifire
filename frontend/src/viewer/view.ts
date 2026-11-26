/** Vista ortográfica que encaja la cuadrícula de la imagen en el contenedor. */
export interface ImageViewState {
  target: [number, number, number]
  zoom: number
}

/** Lo que tapa la interfaz por cada lado del visor, en px (las variables `--cromo-*`). */
export interface Margin {
  top: number
  right: number
  bottom: number
  left: number
}

const NO_MARGIN: Margin = { top: 0, right: 0, bottom: 0, left: 0 }

/** La imagen entera en lo que deja libre la interfaz (`margin`), con un 5 % de aire, y su centro en el centro de esa
 *  área: la imagen sigue debajo de los paneles, pero se ve entera sin moverla. Con `maxZoom`, no más cerca. */
export function fitView(
  grid: { width: number; height: number },
  width: number,
  height: number,
  margin: Margin = NO_MARGIN,
  maxZoom = Infinity,
): ImageViewState {
  const free = [Math.max(1, width - margin.left - margin.right), Math.max(1, height - margin.top - margin.bottom)]
  const fit = Math.min(free[0]! / grid.width, free[1]! / grid.height) * 0.95
  const zoom = Number.isFinite(fit) && fit > 0 ? Math.min(Math.log2(fit), maxZoom) : 0
  const scale = 2 ** zoom
  return {
    target: [
      grid.width / 2 - (margin.left - margin.right) / (2 * scale),
      grid.height / 2 - (margin.top - margin.bottom) / (2 * scale),
      0,
    ],
    zoom,
  }
}
