// Cómo se pintan nuestras capas sobre el terreno, como en la app: el color dice qué es. Lo usan la diapositiva del
// análisis y la transición a la app (con el estilo del Visor nuevo) y la de resultados (relleno y trama).

/** Un MultiPolygon de GeoJSON: cada polígono, con su exterior y sus agujeros. */
export type MultiPolygon = [number, number][][][]

export type Kind = 'active_fire' | 'burned_area' | 'smoke'

/**
 * El color de cada capa en el visor de la app (KIND_COLOR de frontend/src/viewer/styles.ts): dice qué
 * es, el mismo en todos sus niveles. Una prueba comprueba que no se separan.
 */
export const KIND_COLOR: Record<Kind, [number, number, number]> = {
  active_fire: [255, 170, 0],
  burned_area: [200, 30, 110],
  smoke: [220, 220, 220],
}

/**
 * La opacidad del relleno, la del visor (FILL_ALPHA de frontend/src/viewer/styles.ts, 150 de 255). Nuestras capas de
 * mapa se pintan después del tono de la escena (`MapLayers`), así que salen como en el visor.
 */
export const FILL_ALPHA = 150 / 255

/** El relleno de una capa, como color CSS. */
export function fillColor(kind: Kind): string {
  return `rgb(${KIND_COLOR[kind].join(' ')} / ${FILL_ALPHA})`
}

/** Una trama de rayas, en px de pantalla, como las de deck.gl: el grosor de la raya, el hueco y su giro. */
export interface Hatch {
  /** 45: las rayas bajan hacia la derecha (\); −45: suben (/). */
  angle: 45 | -45
  strokeWidth: number
  gap: number
}

/**
 * La trama de cada capa, la del visor (HATCH_MAPPING de frontend/src/viewer/pattern.ts): la de la zona
 * potencialmente oculta va en el otro sentido y más fina, para que donde tapa lo posible salga una trama cruzada.
 */
export const HATCH: Record<Kind, Hatch> = {
  burned_area: { angle: 45, strokeWidth: 2, gap: 4 },
  active_fire: { angle: 45, strokeWidth: 2, gap: 4 },
  smoke: { angle: -45, strokeWidth: 1, gap: 5 },
}

/**
 * Desde el Visor nuevo, la app pinta sus capas como en su mapa (frontend/src/viewer/styles.ts, border.ts y
 * frontend/src/map/mapLayers.ts), y así las pinta la escena en el análisis y en la transición: los rellenos, con la
 * opacidad con que abre la app (INITIAL_OPACITY, el deslizador «Relleno»), que no apaga las líneas.
 */
export const FILL_OPACITY = 0.8

/** El relleno del área quemada (BURNED_AREA_FILL): un tono por nivel, sin trama; lo probable tapa lo posible. */
export const BURNED_AREA_FILL = {
  color: KIND_COLOR.burned_area.map((c) => Math.round(c * 0.55)) as [number, number, number],
  alpha: { high: 140, nominal: 78 } as Record<string, number>,
}

/** Las zonas que se salvaron (SAVED_ZONES_FILL): dentro del perímetro del incendio y sin quemar, en verde. */
export const SAVED_ZONES_FILL = { color: [60, 200, 90] as [number, number, number], alpha: 90 }

/** El humo, solo su trama, sin línea y más transparente que los rellenos (MAP_SMOKE_ALPHA, de 255). */
export const SMOKE_HATCH_ALPHA = 90

/**
 * Las líneas del área quemada, en px de pantalla (`burnedAreaLayers` de border.ts): el perímetro del incendio, con un
 * halo negro, y los trozos sueltos (el nivel bajo), punteados: trazo y hueco, en anchos de la línea.
 */
export const BURNED_LINES = {
  perimeter: { width: 2.5, halo: { width: 6, rgba: [0, 0, 0, 102] } },
  loosePieces: { width: 2, dash: [1, 1.5] },
}

/** El fuego activo de un solo trazo (`fireLayers` de mapLayers.ts): su línea y su halo negro, en px de pantalla. */
export const FIRE_LINES = { width: 1.5, halo: { width: 4, rgba: [0, 0, 0, 115] } }

/** Un color CSS con su opacidad (0–1). */
export function rgba([r, g, b]: readonly number[], alpha: number): string {
  return `rgb(${r} ${g} ${b} / ${alpha})`
}

/** Un color CSS de relleno, con su alfa (de 255, como en la app) y la opacidad con que abre la app (`FILL_OPACITY`). */
export function fillRgba(color: readonly number[], alpha255: number): string {
  return rgba(color, (alpha255 / 255) * FILL_OPACITY)
}

/** Un color CSS de línea, de [r, g, b, a] con el alfa de 255, como los halos de la app. */
export function lineRgba(color: readonly number[]): string {
  return rgba(color, (color[3] ?? 255) / 255)
}

/** La trama de una capa como fondo CSS, para las leyendas: las mismas rayas, en px de la página. */
export function hatchBackground(kind: Kind): string {
  const { angle, strokeWidth, gap } = HATCH[kind]
  return `repeating-linear-gradient(${angle}deg, ${fillColor(kind)} 0 ${strokeWidth}px, transparent ${strokeWidth}px ${strokeWidth + gap}px)`
}

/**
 * La trama de una capa para rellenar en un lienzo: sus rayas a 45°, de `color`. `px` es lo que mide un píxel de
 * pantalla en las unidades del lienzo sin transformar, que son las del patrón.
 */
export function hatch(ctx: CanvasRenderingContext2D, color: string, { angle, strokeWidth, gap }: Hatch, px: number): CanvasPattern {
  // una baldosa cuadrada cruzada por la diagonal: entre raya y raya hay su lado entre √2
  const size = Math.round((strokeWidth + gap) * px * Math.SQRT2)
  const tile = document.createElement('canvas')
  tile.width = size
  tile.height = size
  const t = tile.getContext('2d')
  if (!t) throw new Error('Sin canvas 2D')
  t.strokeStyle = color
  t.lineWidth = strokeWidth * px
  for (const k of [-size, 0, size]) {
    t.beginPath()
    t.moveTo(k, angle === 45 ? 0 : size)
    t.lineTo(k + size, angle === 45 ? size : 0)
    t.stroke()
  }
  const pattern = ctx.createPattern(tile, 'repeat')
  if (!pattern) throw new Error('Sin trama')
  return pattern
}

/**
 * Los anillos de un MultiPolygon como un solo camino. Se arma como texto SVG y se le pasa entero a
 * Path2D: llamar a `lineTo` por vértice (276 000 en el área quemada del 24 jul) tarda casi 2 s.
 */
export function outline(polygons: MultiPolygon): Path2D {
  const rings = polygons.flat().map((ring) => `M${ring.map(([x, y]) => `${x} ${y}`).join('L')}Z`)
  return new Path2D(rings.join(''))
}
