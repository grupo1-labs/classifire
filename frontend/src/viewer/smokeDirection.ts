import { PathLayer } from '@deck.gl/layers'

import type { SmokeDirection } from '@/api/types'

/** Los 8 rumbos, de 45° en 45° desde arriba (o desde el norte) en sentido horario. */
const COMPASS = ['N', 'NE', 'E', 'SE', 'S', 'SO', 'O', 'NO']

/** El rumbo más cercano: cada uno cubre ±22,5° alrededor del suyo. */
function compassPoint(deg: number): string {
  return COMPASS[Math.round((((deg % 360) + 360) % 360) / 45) % 8]!
}

/** "±30°": en grados enteros, porque no es un intervalo de confianza. */
function uncertaintyLabel(deg: number): string {
  return `±${Math.round(deg)}°`
}

const REFERENCE_TEXT: Record<SmokeDirection['reference'], string> = {
  image: 'respecto a la imagen',
  true_north: 'respecto al norte',
}

/** "Humo hacia el NE (±30°, respecto a la imagen): viento en altura del SO". El viento en altura viene del
 *  rumbo contrario; nunca se dice "viento" a secas, porque no es el de superficie (GLOSSARY).
 *  Sin dirección, una frase neutra: el porqué ("Sin pluma clara" o "Plumas en direcciones distintas…") ya es
 *  un aviso de la capa de humo. */
export function smokeDirectionText(direction: SmokeDirection | null): string {
  if (!direction) return 'Sin dirección del humo'
  const { toward_deg, uncertainty_deg, reference } = direction
  return (
    `Humo hacia el ${compassPoint(toward_deg)} (${uncertaintyLabel(uncertainty_deg)}, ${REFERENCE_TEXT[reference]}): ` +
    `viento en altura del ${compassPoint(toward_deg + 180)}`
  )
}

/** x a la derecha e y hacia abajo: en píxeles de la imagen (como `source_px` y los contornos) o en px de pantalla. */
export type Point = [number, number]

/** El punto a `length` de `from` hacia `bearingDeg` (0° arriba, en sentido horario). */
function pointAt([x, y]: Point, bearingDeg: number, length: number): Point {
  const rad = (bearingDeg * Math.PI) / 180
  return [x + length * Math.sin(rad), y - length * Math.cos(rad)]
}

export interface Arrow {
  /** Del origen a la punta. */
  shaft: [Point, Point]
  /** Las dos alas y la punta, en medio. */
  head: [Point, Point, Point]
}

function arrow(from: Point, bearingDeg: number, length: number, headLength: number): Arrow {
  const tip = pointAt(from, bearingDeg, length)
  return {
    shaft: [from, tip],
    head: [pointAt(tip, bearingDeg + 150, headLength), tip, pointAt(tip, bearingDeg - 150, headLength)],
  }
}

/** Px de pantalla (CSS) que ocupa un píxel de la imagen: en la vista ortográfica, zoom 0 es 1 a 1. */
const pixelSizeOnScreen = (zoom: number) => 2 ** zoom

/** Px de pantalla de la flecha de cada pluma y de su punta, a cualquier zoom. */
export const ARROW_PX = 64
const HEAD_PX = 12

/** Sobre la imagen, una flecha por pluma: sale del centro de su frente (`source_px`) hacia su rumbo y mide lo
 *  mismo en pantalla a cualquier zoom. Sin sector: no se pinta encima de la pluma ni se lee como su tamaño (R11 §5.3,
 *  Padilla et al.). */
export function plumeArrows({ plumes }: SmokeDirection, zoom: number): Arrow[] {
  const imagePerScreenPx = 1 / pixelSizeOnScreen(zoom)
  return plumes.map((plume) =>
    arrow(plume.source_px, plume.toward_deg, ARROW_PX * imagePerScreenPx, HEAD_PX * imagePerScreenPx),
  )
}

/** Las flechas de las plumas en el visor, encima de todo: trazos blancos con un borde oscuro, para verse sobre
 *  cualquier fondo. Sin picking. La dirección con su incertidumbre va en la leyenda. */
export function smokeDirectionLayers(direction: SmokeDirection | null, zoom: number) {
  if (!direction) return []
  const line = {
    data: plumeArrows(direction, zoom).flatMap(({ shaft, head }) => [shaft, head]),
    getPath: (path: Point[]) => path,
    widthUnits: 'pixels' as const,
    jointRounded: true,
    capRounded: true,
  }
  return [
    new PathLayer<Point[]>({ id: 'smoke-direction-casing', ...line, getColor: [0, 0, 0, 160], getWidth: 4 }),
    new PathLayer<Point[]>({ id: 'smoke-direction', ...line, getColor: [255, 255, 255], getWidth: 2 }),
  ]
}
