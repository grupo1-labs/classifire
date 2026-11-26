import { LayerExtension } from '@deck.gl/core'
import { PathStyleExtension, type PathStyleExtensionProps } from '@deck.gl/extensions'
import { BitmapLayer, PathLayer, type PathLayerProps } from '@deck.gl/layers'

import type { Analysis, Level } from '@/api/types'

import { DATA_COLOR } from './styles'

/** El área quemada en el visor, como en el mapa: el relleno en una imagen (`map/burnedAreaImage.ts`)
 *  y, encima, sus líneas en deck.gl, con el grosor y el trazo de las del mapa (`map/MapView.tsx`). */

type Point = [number, number]

/** El relleno del área quemada, ya pintado, y dónde va: izquierda, abajo, derecha y arriba, en píxeles de la imagen. */
export interface BurnedAreaFill {
  image: ImageData
  bounds: [number, number, number, number]
}

/** Lo que se ve del área quemada: lo de «Capas». */
export interface BurnedAreaView {
  /** «Perímetro del incendio»: su línea, con el halo. */
  firePerimeter: boolean
  /** «Área quemada»: el relleno y las demás líneas. */
  burned: boolean
  /** «Niveles de confianza»: la línea del nivel probable. */
  levels: boolean
  /** «Ocultar el nivel bajo»: sin los trozos sueltos. */
  hideLow: boolean
  /** La opacidad del relleno, de 0 a 1. Las líneas no la siguen. */
  opacity: number
  /** Si ya se ha pedido la línea del nivel probable: con Ávila-Madrid son 137.000 puntos, que no se teselan hasta
   *  entonces. */
  levelsWanted: boolean
}

const BURNED: [number, number, number] = DATA_COLOR.burned_area
const NONE: Point[][] = []

/** Los anillos de un nivel del área quemada, o los del perímetro del incendio, en píxeles, una vez por análisis:
 *  deck.gl compara `data` por referencia. */
const RINGS = new WeakMap<Analysis, Partial<Record<Level | 'fire_perimeter', Point[][]>>>()

function rings(analysis: Analysis, of: Level | 'fire_perimeter'): Point[][] {
  let byLevel = RINGS.get(analysis)
  if (!byLevel) RINGS.set(analysis, (byLevel = {}))
  const layer = analysis.layers.find((l) => l.kind === 'burned_area' && l.status === 'ok')
  return (byLevel[of] ??=
    of === 'fire_perimeter'
      ? (layer?.fire_perimeter?.pixel.coordinates.flat() ?? NONE)
      : (layer?.contours?.pixel.features ?? [])
          .filter((f) => f.properties.level === of)
          .flatMap((f) => f.geometry.coordinates.flat()))
}

/** El halo del perímetro del incendio se difumina en la mitad de fuera de cada lado (1,5 px de los 3 px), como el
 *  `line-blur` de la línea del mapa. */
class HaloExtension extends LayerExtension {
  static extensionName = 'HaloExtension'

  getShaders() {
    return { inject: { 'fs:DECKGL_FILTER_COLOR': 'color.a *= clamp(2.0 * (1.0 - abs(geometry.uv.x)), 0.0, 1.0);' } }
  }
}

const HALO = new HaloExtension()
const DASH = new PathStyleExtension({ dash: true })

/** Una línea del área quemada: siempre la misma capa, con los mismos datos; encender o apagar solo cambia `visible`. */
function line(
  id: string,
  data: Point[][],
  visible: boolean,
  style: Partial<PathLayerProps<Point[]> & PathStyleExtensionProps<Point[]>>,
) {
  return new PathLayer<Point[], PathStyleExtensionProps<Point[]>>({
    id,
    data,
    getPath: (path) => path,
    widthUnits: 'pixels',
    jointRounded: true,
    capRounded: true,
    visible,
    ...style,
  })
}

/** Las capas del área quemada en el visor, de abajo arriba, como en el mapa:
 *  - el relleno, en una imagen, con la opacidad del relleno;
 *  - la línea punteada de los trozos sueltos (el nivel bajo), salvo al ocultar el nivel bajo;
 *  - con «Niveles de confianza», la línea discontinua del nivel probable;
 *  - la línea del perímetro del incendio, de 2,5 px y con un halo oscuro.
 *  Sin picking: el tooltip busca sus zonas en `burnedZonesAt`. Sin área quemada, ninguna. */
export function burnedAreaLayers(analysis: Analysis, fill: BurnedAreaFill | null, view: BurnedAreaView) {
  if (!analysis.layers.some((l) => l.kind === 'burned_area' && l.status === 'ok')) return []
  const { firePerimeter, burned, levels, hideLow, opacity, levelsWanted } = view
  const perimeter = rings(analysis, 'fire_perimeter')
  return [
    ...(fill
      ? [new BitmapLayer({ id: 'burned-area-fill', image: fill.image, bounds: fill.bounds, opacity, visible: burned })]
      : []),
    line('burned-area-loose-pieces', rings(analysis, 'low'), burned && !hideLow, {
      getColor: [...BURNED, 255],
      getWidth: 2,
      extensions: [DASH],
      getDashArray: [1, 1.5],
    }),
    line('burned-area-levels', levelsWanted ? rings(analysis, 'high') : NONE, burned && levels, {
      getColor: [...BURNED, 255],
      getWidth: 1.5,
      extensions: [DASH],
      getDashArray: [2, 2],
    }),
    line('fire-perimeter-halo', perimeter, firePerimeter, { getColor: [0, 0, 0, 102], getWidth: 6, extensions: [HALO] }),
    line('fire-perimeter', perimeter, firePerimeter, { getColor: [...BURNED, 255], getWidth: 2.5 }),
  ]
}
