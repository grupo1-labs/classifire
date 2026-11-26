import { smooth } from '../deck/timeline'
import type { Box } from './appView'
import { GRID } from './emsComparison'
import {
  BURNED_AREA_FILL,
  BURNED_LINES,
  FILL_ALPHA,
  FIRE_LINES,
  HATCH,
  KIND_COLOR,
  SAVED_ZONES_FILL,
  SMOKE_HATCH_ALPHA,
  fillRgba,
  hatch,
  lineRgba,
  outline,
  rgba,
  type Kind,
  type MultiPolygon,
} from './mapStyle'
import { burnedAreaLines, type Point } from './perimeter'

// Nuestras capas sobre el terreno (diapositiva del análisis): lo que trae analysis.json,
// una capa tras otra, con los colores, las tramas y las cifras del visor de la app. Entra lo que haya:
// si el análisis no trae una capa, no entra, y si la trae, entra sin tocar la presentación.

/** Una medida de analysis.json: cifra, unidad y horquilla o cota. */
export interface Measure {
  value: number
  unit: string
  range: [number, number] | null
  bound: 'lower' | 'upper' | null
}

/** Lo que se lee de cada capa de analysis.json. */
export interface AnalysisLayer {
  kind: string
  status?: string
  contours: { pixel: { features: { properties: { level: string }; geometry: { coordinates: MultiPolygon } }[] } } | null
  /** La línea del perímetro del incendio del área quemada, en píxeles de la escena. */
  fire_perimeter?: { pixel: { coordinates: MultiPolygon } } | null
  measures?: { area: Measure; by_level: { level: string; area: Measure }[] } | null
}

/** La dirección del humo: el consenso y cada pluma, con el centro de su frente en píxeles (x, y). */
export interface SmokeDirection {
  toward_deg: number
  uncertainty_deg: number
  reference: 'image' | 'true_north'
  plumes: { toward_deg: number; source_px: [number, number] }[]
}

/** Lo que se lee de analysis.json para las capas y sus cifras. */
export interface Analysis {
  layers: AnalysisLayer[]
  smoke_direction?: SmokeDirection | null
}

/** Un paso de la entrada: una capa o la dirección del humo, con su título y sus cifras. */
export interface Step {
  id: Kind | 'smoke_direction'
  title: string
  /** La cifra principal, con su horquilla. */
  figure: string
  /** Lo que la acompaña: el reparto por niveles, qué es la zona oculta o el viento en altura. */
  detail: string | null
}

/** El orden en que entran: dónde arde, qué se ha quemado y qué tapa el humo. Luego, hacia dónde va. */
const ENTRY_ORDER: Kind[] = ['active_fire', 'burned_area', 'smoke']

/** Los títulos, con los términos del glosario. El humo se lee como lo que no vemos en True Color. */
const TITLE: Record<Kind, string> = {
  active_fire: 'Fuego activo',
  burned_area: 'Área quemada',
  smoke: 'Zona potencialmente oculta',
}

/** Los nombres de los niveles en la app (levelLabel de frontend/src/measures/format.ts). */
function levelLabel(kind: Kind, level: string): string {
  if (kind === 'burned_area') return level === 'high' ? 'probable' : level === 'nominal' ? 'posible' : 'bajo'
  return ({ high: 'alto', nominal: 'medio', low: 'bajo' } as Record<string, string>)[level] ?? level
}

/** Los rótulos del área acumulada de cada nivel, como cumulativeLevelLabels de la app: "alto", "alto o medio"… */
function cumulativeLevelLabels(kind: Kind, levels: string[]): string[] {
  const list = new Intl.ListFormat('es-ES', { type: 'disjunction' })
  const labels = levels.map((level) => levelLabel(kind, level))
  return labels.map((_, i) => list.format(labels.slice(0, i + 1)))
}

/** Con separador de miles siempre (9.586), como formatNumber de la app. */
function formatNumber(value: number, digits: number): string {
  return new Intl.NumberFormat('es-ES', { maximumFractionDigits: digits, useGrouping: 'always' }).format(value)
}

/** Una medida con su unidad y su horquilla o su cota, como formatMeasure de la app: "15.099 ha (13.416–17.030)". */
export function formatMeasure({ value, unit, range, bound }: Measure): string {
  const digits = unit !== 'ha' ? 0 : Math.abs(value) >= 100 ? 0 : Math.abs(value) >= 1 ? 1 : 2
  const prefix = bound === 'lower' ? '≥ ' : bound === 'upper' ? '≤ ' : ''
  const text = `${prefix}${formatNumber(value, digits)} ${unit}`
  return range ? `${text} (${formatNumber(range[0], digits)}–${formatNumber(range[1], digits)})` : text
}

/** De dónde se cuentan los grados, como en la app. */
const REFERENCE_TEXT: Record<SmokeDirection['reference'], string> = {
  image: 'respecto a la imagen',
  true_north: 'respecto al norte',
}

/** El rumbo más cercano de los 8, de 45° en 45° desde arriba en sentido horario, como en la app. */
function compassPoint(deg: number): string {
  return ['N', 'NE', 'E', 'SE', 'S', 'SO', 'O', 'NO'][Math.round((((deg % 360) + 360) % 360) / 45) % 8]!
}

/** Las capas del análisis que se pintan: las que aplican y traen contornos o medidas, en el orden en que entran. */
export function shownLayers(analysis: Analysis): (AnalysisLayer & { kind: Kind })[] {
  return ENTRY_ORDER.flatMap((kind) => {
    const layer = analysis.layers.find((l) => l.kind === kind)
    return layer && (layer.status ?? 'ok') === 'ok' ? [{ ...layer, kind }] : []
  })
}

/** Lo que entra, en orden: cada capa que trae el análisis y, si la trae, la dirección del humo. */
export function analysisSteps(analysis: Analysis): Step[] {
  const steps: Step[] = shownLayers(analysis).flatMap(({ kind, measures }) => {
    if (!measures) return []
    // El área de un nivel cuenta también los más seguros, para que nadie los sume: la del último es la cifra.
    const labels = cumulativeLevelLabels(kind, measures.by_level.map((l) => l.level))
    const levels = measures.by_level.map(({ area }, i) => `${labels[i]} ${formatMeasure(area)}`)
    const detail = kind === 'smoke' ? 'El suelo que el humo tapa en True Color' : levels.length > 1 ? levels.join(' · ') : null
    return [{ id: kind, title: TITLE[kind], figure: formatMeasure(measures.area), detail }]
  })
  const direction = analysis.smoke_direction
  if (direction) {
    steps.push({
      id: 'smoke_direction',
      title: 'Dirección del humo',
      figure: `Hacia el ${compassPoint(direction.toward_deg)} (±${Math.round(direction.uncertainty_deg)}°)`,
      // el viento en altura viene del rumbo contrario; nunca "viento" a secas (GLOSSARY)
      detail: `Viento en altura del ${compassPoint(direction.toward_deg + 180)}, ${REFERENCE_TEXT[direction.reference]}`,
    })
  }
  return steps
}

// --- La entrada en la transición --------------------------------------

/** El valor de escena `analysis` con todo dentro: el `LAYERS` de slides.tsx, al que la transición lo lleva. */
export const ANALYSIS_FULL = 4

/** Lo que entra por separado: cada paso y, aparte del área quemada, la línea del perímetro del incendio, que se traza. */
export type Part = Step['id'] | 'fire_perimeter'

/**
 * Cuándo entra cada parte, en fracciones del fundido de la transición (4 s): el perímetro del incendio se traza en
 * 2,2 s (del 0,3 al 2,5), y después, en algo menos de 1 s, el área quemada y el fuego activo, y tras ellos el humo y su
 * dirección. Todo ha entrado a los 3,7 s, antes de que llegue la cámara y la app se funda encima: lo último que se ve
 * es lo que pinta la app.
 */
const ENTRY: Record<Part, readonly [number, number]> = {
  fire_perimeter: [0.07, 0.62],
  burned_area: [0.6, 0.78],
  active_fire: [0.66, 0.84],
  smoke: [0.72, 0.88],
  smoke_direction: [0.77, 0.92],
}

export const PARTS = Object.keys(ENTRY) as Part[]

/**
 * La fracción del fundido de la transición que ha pasado cuando el valor `analysis` vale `value`. En la transición
 * sube desde 0 hasta `ANALYSIS_FULL` con la curva de los fundidos (`blendProgress`, un smoothstep): aquí se deshace,
 * para que el trazo vaya a velocidad constante. Si se vuelve a la transición a medio fundido, el valor sale del que
 * tenía y lo que ya había entrado no vuelve a entrar.
 */
function blendTime(value: number): number {
  const u = Math.min(Math.max(value / ANALYSIS_FULL, 0), 1)
  return 0.5 - Math.sin(Math.asin(1 - 2 * u) / 3)
}

/**
 * Cuánto ha entrado una parte (0–1) cuando el valor `analysis` vale `value`: lo trazado del perímetro del incendio,
 * a velocidad constante, y la opacidad de las demás, con la curva de los fundidos.
 */
export function partProgress(value: number, part: Part): number {
  const [from, to] = ENTRY[part]
  const k = Math.min(Math.max((blendTime(value) - from) / (to - from), 0), 1)
  // en los extremos, exactos: el asin deja 1e-16 de más o de menos
  const t = value >= ANALYSIS_FULL ? 1 : value <= 0 ? 0 : k
  return part === 'fire_perimeter' ? t : smooth(t)
}

// --- El dibujo, en un lienzo por paso ----------------------------------------------

/**
 * Píxeles de la escena por píxel de pantalla con que se pintan los grosores, las tramas y las flechas, que se dan en
 * px de pantalla, como en el visor: los del encuadre del análisis (`ANALYSIS`), 3 a 1920 px de ancho. El encuadre ve
 * el mismo ancho de escena en cualquier pantalla, así que a otro ancho va en proporción, en pasos de un 9 % para no
 * volver a pintar los lienzos por un cambio pequeño de la ventana. En la transición, el visor de la app enseña la
 * imagen a una escala parecida: un 4 % más pequeña a 1920 px de ancho y un 15 % a 1366.
 */
export function drawScale(screenWidth: number): number {
  return 3 * 2 ** (Math.round(Math.log2(1920 / screenWidth) * 8) / 8)
}

/** Cada lienzo cubre la escena a la mitad (1932 × 1282). */
export const CANVAS_SCALE = 0.5

/**
 * El orden de dibujo, de abajo arriba, el del visor: lo quemado debajo, con la línea del perímetro del incendio, luego
 * el humo y el fuego encima. La flecha, encima de todo.
 */
export const DRAW_ORDER: Part[] = ['burned_area', 'fire_perimeter', 'smoke', 'active_fire', 'smoke_direction']

/** Los polígonos de unos niveles de una capa, juntos. */
function levelPolygons(layer: AnalysisLayer, levels: string[]): MultiPolygon {
  return (layer.contours?.pixel.features ?? []).filter((f) => levels.includes(f.properties.level)).flatMap((f) => f.geometry.coordinates)
}

/**
 * Pinta una capa en un lienzo que cubre la escena a `scale` (x = columna, y = fila), como la app desde el Visor nuevo
 *Con sus capas al abrirla: el área quemada (`drawBurnedArea`), el humo, solo su trama, y el fuego activo de
 * un solo trazo. `px` son los píxeles de la escena por px de pantalla (`drawScale`).
 */
export function drawLayer(ctx: CanvasRenderingContext2D, layer: AnalysisLayer & { kind: Kind }, px: number, scale = CANVAS_SCALE) {
  ctx.save()
  ctx.scale(scale, scale)
  ctx.lineJoin = 'round'
  if (layer.kind === 'burned_area') drawBurnedArea(ctx, layer, px)
  else if (layer.kind === 'smoke') {
    // el humo (`smokeLayer` de mapLayers.ts): solo su trama, suave y sin línea; el patrón va en píxeles del lienzo
    const pattern = hatch(ctx, fillRgba(KIND_COLOR.smoke, SMOKE_HATCH_ALPHA), HATCH.smoke, px * scale)
    pattern.setTransform(new DOMMatrix().scale(1 / scale))
    ctx.fillStyle = pattern
    ctx.fill(outline(levelPolygons(layer, ['high', 'nominal', 'low'])), 'evenodd')
  } else {
    // el fuego activo de un solo trazo (`fireLayers` de mapLayers.ts): sus niveles juntos, con un halo, el relleno y la línea
    const path = outline(levelPolygons(layer, ['high', 'nominal', 'low']))
    ctx.strokeStyle = lineRgba(FIRE_LINES.halo.rgba)
    ctx.lineWidth = FIRE_LINES.halo.width * px
    ctx.stroke(path)
    ctx.fillStyle = fillRgba(KIND_COLOR.active_fire, FILL_ALPHA * 255)
    ctx.fill(path, 'evenodd')
    ctx.strokeStyle = rgba(KIND_COLOR.active_fire, 1)
    ctx.lineWidth = FIRE_LINES.width * px
    ctx.stroke(path)
  }
  ctx.restore()
}

/**
 * El área quemada, como la pinta el Visor (border.ts y burnedAreaImage.ts), de abajo arriba:
 * - las zonas que se salvaron: dentro del perímetro del incendio y sin quemar, en verde;
 * - el relleno, un tono por nivel y sin trama: cada píxel lleva uno solo, y lo probable tapa lo posible;
 * - los trozos sueltos (el nivel bajo), con una línea punteada.
 * Encima va la línea del perímetro del incendio, en su propio lienzo (`drawFirePerimeter`), porque se traza aparte.
 * Los rellenos llevan la opacidad con que abre la app; las líneas, no.
 */
function drawBurnedArea(ctx: CanvasRenderingContext2D, layer: AnalysisLayer, px: number) {
  const { perimeter, loosePieces } = burnedAreaLines(layer)
  const perimeterPath = outline(perimeter)
  ctx.fillStyle = fillRgba(SAVED_ZONES_FILL.color, SAVED_ZONES_FILL.alpha)
  ctx.fill(perimeterPath, 'evenodd')
  // cada píxel, un solo valor, como en burnedAreaImage.ts: el relleno de cada nivel borra lo que hay debajo (el verde
  // de lo que se salvó y, en lo probable, lo posible) antes de pintarse
  for (const level of ['nominal', 'high']) {
    const path = outline(levelPolygons(layer, [level]))
    ctx.save()
    ctx.clip(path, 'evenodd')
    ctx.clearRect(0, 0, ctx.canvas.width / ctx.getTransform().a, ctx.canvas.height / ctx.getTransform().d)
    ctx.fillStyle = fillRgba(BURNED_AREA_FILL.color, BURNED_AREA_FILL.alpha[level] ?? 0)
    ctx.fill(path, 'evenodd')
    ctx.restore()
  }
  const line = rgba(KIND_COLOR.burned_area, 1)
  ctx.strokeStyle = line
  ctx.lineCap = 'butt'
  ctx.lineWidth = BURNED_LINES.loosePieces.width * px
  ctx.setLineDash(BURNED_LINES.loosePieces.dash.map((d) => d * BURNED_LINES.loosePieces.width * px))
  ctx.stroke(outline(loosePieces))
  ctx.setLineDash([])
}

/**
 * La línea del perímetro del incendio del área quemada, con su halo negro, como la traza el Visor encima de lo demás
 * del área quemada, en un lienzo que cubre la escena a `scale`. `px` son los píxeles de la escena por px de pantalla.
 */
export function drawFirePerimeter(ctx: CanvasRenderingContext2D, layer: AnalysisLayer, px: number, scale = CANVAS_SCALE) {
  const path = outline(burnedAreaLines(layer).perimeter)
  ctx.save()
  ctx.scale(scale, scale)
  ctx.lineJoin = 'round'
  ctx.lineCap = 'round'
  const { halo } = BURNED_LINES.perimeter
  ctx.strokeStyle = lineRgba(halo.rgba)
  ctx.lineWidth = halo.width * px
  ctx.stroke(path)
  ctx.strokeStyle = rgba(KIND_COLOR.burned_area, 1)
  ctx.lineWidth = BURNED_LINES.perimeter.width * px
  ctx.stroke(path)
  ctx.restore()
}

/** Cómo es la flecha de una pluma, en px de pantalla: su largo, el de sus alas, su borde oscuro y su trazo blanco. */
interface ArrowLook {
  length: number
  head: number
  casing: number
  core: number
}

/**
 * La del visor, que mide lo mismo en pantalla a cualquier zoom (ARROW_PX, HEAD_PX y los grosores de
 * `smokeDirectionLayers`, en frontend/src/viewer/smokeDirection.ts).
 */
const VIEWER_ARROW: ArrowLook = { length: 64, head: 12, casing: 4, core: 2 }

/** La de la diapositiva del análisis, más grande para que se lea en su encuadre: 8 km a 1920 px de ancho. */
const ANALYSIS_ARROW: ArrowLook = { length: 400 / 3, head: 30, casing: 5, core: 2.5 }

/** La flecha de una pluma, en píxeles de la escena: el asta, del centro de su frente a la punta, y la punta con sus alas. */
export interface PlumeArrow {
  shaft: [Point, Point]
  head: [Point, Point, Point]
}

/**
 * Una flecha por pluma, como en el visor: sale del centro de su frente hacia su rumbo (0° arriba, en sentido
 * horario), con el aspecto `look` a `px` píxeles de la escena por px de pantalla.
 */
function plumeArrows({ plumes }: SmokeDirection, { length, head }: ArrowLook, px: number): PlumeArrow[] {
  const at = ([x, y]: Point, deg: number, d: number): Point => {
    const rad = (deg * Math.PI) / 180
    return [x + d * Math.sin(rad), y - d * Math.cos(rad)]
  }
  return plumes.map(({ source_px, toward_deg }) => {
    const tip = at(source_px, toward_deg, length * px)
    return { shaft: [source_px, tip], head: [at(tip, toward_deg + 150, head * px), tip, at(tip, toward_deg - 150, head * px)] }
  })
}

/** Píxeles de la escena por px de pantalla en el visor de la app, que enseña la imagen en `image` (ver `viewerImage`). */
const viewerScale = (image: Box) => GRID.width / image.width

/** Las flechas del visor de la app, donde las pinta: las de la transición, que acaban justo encima de las suyas. */
export function viewerPlumeArrows(direction: SmokeDirection, image: Box): PlumeArrow[] {
  return plumeArrows(direction, VIEWER_ARROW, viewerScale(image))
}

/** Traza unas flechas blancas con su borde oscuro, con los grosores de `look` a `px` píxeles de la escena por px de pantalla. */
function strokeArrows(ctx: CanvasRenderingContext2D, arrows: PlumeArrow[], { casing, core }: ArrowLook, px: number, scale: number) {
  ctx.save()
  ctx.scale(scale, scale)
  ctx.lineJoin = 'round'
  ctx.lineCap = 'round'
  const path = new Path2D()
  for (const { shaft, head } of arrows) {
    path.moveTo(...shaft[0])
    path.lineTo(...shaft[1])
    path.moveTo(...head[0])
    path.lineTo(...head[1])
    path.lineTo(...head[2])
  }
  for (const [width, color] of [
    [casing, 'rgb(0 0 0 / 0.63)'],
    [core, '#fff'],
  ] as const) {
    ctx.lineWidth = width * px
    ctx.strokeStyle = color
    ctx.stroke(path)
  }
  ctx.restore()
}

/** Pinta la flecha de cada pluma de la diapositiva del análisis, a `px` píxeles de la escena por px de pantalla. */
export function drawPlumes(ctx: CanvasRenderingContext2D, direction: SmokeDirection, px: number, scale = CANVAS_SCALE) {
  strokeArrows(ctx, plumeArrows(direction, ANALYSIS_ARROW, px), ANALYSIS_ARROW, px, scale)
}

/** Pinta las flechas del visor donde las pinta la app (`viewerPlumeArrows`). */
export function drawViewerPlumes(ctx: CanvasRenderingContext2D, direction: SmokeDirection, image: Box, scale = CANVAS_SCALE) {
  strokeArrows(ctx, viewerPlumeArrows(direction, image), VIEWER_ARROW, viewerScale(image), scale)
}
