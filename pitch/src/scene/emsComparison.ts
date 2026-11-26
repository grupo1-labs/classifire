import { Vector3 } from 'three'
import type { Analysis } from './analysisLayers'
import { HATCH, fillColor, hatch, outline, type MultiPolygon } from './mapStyle'
import { K } from './coords'

// La comparación de la diapositiva de resultados: nuestra área quemada frente al perímetro de
// Copernicus EMS del 26 jul, en píxeles de la escena (x = columna, y = fila, el píxel en
// [c, c + 1]), como los contornos de analysis.json.


/** Lo que prepara pitch/scripts/ems.py en public/ems-26jul.json. */
export interface EmsPerimeter {
  source: string
  /** El área quemada de EMS, generalizada para que se lea como un perímetro. */
  burned: MultiPolygon
  /** La zona que cartografió EMS: su área de interés en la huella de la imagen, menos lo no analizado. */
  mapped: MultiPolygon
}

/** La rejilla de la escena de la app: 3864 × 2564 píxeles de 20 m. */
export const GRID = { width: 3864, height: 2564, pixel: 20 }

/** Un píxel (o una esquina, con decimales) de la escena de la app, en la escena 3D, a ras del plano z = 0. */
export function pixelToScene(col: number, row: number): Vector3 {
  return new Vector3((col - GRID.width / 2) * GRID.pixel * K, (GRID.height / 2 - row) * GRID.pixel * K, 0)
}

/** Un nivel de nuestra área quemada: probable (`high`) o posible (`nominal`). */
export interface BurnedLevel {
  level: string
  polygons: MultiPolygon
}

/** Nuestra área quemada, nivel a nivel. Si el análisis no la trae, nada. */
export function burnedArea(analysis: Analysis): BurnedLevel[] {
  const layer = analysis.layers.find((l) => l.kind === 'burned_area')
  return (layer?.contours?.pixel.features ?? []).map((f) => ({ level: f.properties.level, polygons: f.geometry.coordinates }))
}

/** El relleno del área quemada, el del visor de la app (ver `fillColor`). */
export const BURNED_FILL = fillColor('burned_area')

/** Píxeles de la escena por píxel de pantalla en la diapositiva de resultados, a 1920 px de ancho. */
const SCENE_PX_PER_SCREEN_PX = 2

/** Una caja en píxeles de la escena. */
export interface Box {
  left: number
  top: number
  width: number
  height: number
}

/** La caja de píxeles enteros que rodea un MultiPolygon, con `margin` píxeles más por cada lado. */
export function boxAround(polygons: MultiPolygon, margin: number): Box {
  const points = polygons.flat(2)
  const left = Math.floor(Math.min(...points.map(([x]) => x))) - margin
  const top = Math.floor(Math.min(...points.map(([, y]) => y))) - margin
  const right = Math.ceil(Math.max(...points.map(([x]) => x))) + margin
  const bottom = Math.ceil(Math.max(...points.map(([, y]) => y))) + margin
  return { left, top, width: right - left, height: bottom - top }
}

/**
 * Pinta la comparación en un lienzo que cubre `box`, un píxel del lienzo por píxel de la escena:
 * - nuestra área quemada, como en el visor de la app (probable con relleno, posible con trama), solo
 *   dentro de la zona que cartografió EMS, que es donde se puede comparar;
 * - el borde de esa zona, discontinuo;
 * - el perímetro de EMS, en blanco, también solo dentro de esa zona: el 26 jul, EMS marca quemado también en lo que
 *   da por no analizado.
 * Las líneas llevan un filo oscuro para que se lean sobre el suelo claro y sobre el humo. Los grosores
 * van en píxeles de la escena: en la diapositiva, cada uno ocupa medio píxel de pantalla.
 */
export function drawComparison(ctx: CanvasRenderingContext2D, box: Box, ours: BurnedLevel[], ems: EmsPerimeter) {
  ctx.translate(-box.left, -box.top)
  for (const { level, polygons } of ours) {
    ctx.fillStyle = level === 'high' ? BURNED_FILL : hatch(ctx, BURNED_FILL, HATCH.burned_area, SCENE_PX_PER_SCREEN_PX)
    ctx.fill(outline(polygons), 'evenodd')
  }
  const mapped = outline(ems.mapped)
  ctx.globalCompositeOperation = 'destination-in'
  ctx.fillStyle = '#000'
  ctx.fill(mapped, 'evenodd')
  ctx.globalCompositeOperation = 'source-over'
  ctx.lineJoin = 'round'
  const stroke = (path: Path2D, width: number, color: string, dash: number[] = []) => {
    ctx.setLineDash(dash)
    ctx.lineWidth = width
    ctx.strokeStyle = color
    ctx.stroke(path)
  }
  stroke(mapped, 7, 'rgb(0 0 0 / 0.5)')
  stroke(mapped, 3, 'rgb(255 255 255 / 0.85)', [16, 12])
  const burned = outline(ems.burned)
  ctx.save()
  ctx.clip(mapped, 'evenodd')
  stroke(burned, 11, 'rgb(0 0 0 / 0.7)')
  stroke(burned, 5, '#fff')
  ctx.restore()
}
