import {
  FillStyleExtension,
  type FillStyleExtensionProps,
  PathStyleExtension,
  type PathStyleExtensionProps,
} from '@deck.gl/extensions'
import { PolygonLayer } from '@deck.gl/layers'

import type { Analysis, Feature, Layer, LayerKind, Level, Reason } from '@/api/types'

import { type Hatch, HATCH_MAPPING } from './pattern'
import { DRAW_ORDER, FILL_ALPHA, KIND_COLOR, LEVEL_DRAW_ORDER, levelStyle } from './styles'

export interface Zone {
  polygon: [number, number][][]
  kind: LayerKind
  level: Level
  reasons: Reason[]
}

/** Dónde se dibuja: en los píxeles de la imagen (el visor) o en lon/lat (el mapa). */
export type Space = 'pixel' | 'lonlat'

/** Las zonas de un nivel de una capa, en el espacio pedido a `levelGroups`. */
export interface LevelGroup {
  id: string
  layerId: string
  kind: LayerKind
  level: Level
  zones: Zone[]
  /** Su capa está encendida y, si se pide ocultar el nivel bajo, no es del nivel bajo. */
  visible: boolean
}

function zones(layer: Layer, feature: Feature): Zone[] {
  return feature.geometry.coordinates.map((polygon) => ({
    polygon,
    kind: layer.kind,
    level: feature.properties.level,
    reasons: feature.properties.reasons,
  }))
}

/** Un grupo tal como sale del análisis, sin los interruptores. */
type BuiltGroup = Omit<LevelGroup, 'visible'>

/** Los grupos de cada análisis y espacio, ya construidos. deck.gl compara `data` por referencia: con las mismas
 *  zonas, encender o apagar una capa solo cambia `visible` y no vuelve a teselar ninguna. */
const GROUPS_BY_ANALYSIS = new WeakMap<Analysis, Partial<Record<Space, BuiltGroup[]>>>()

/** Los grupos de un análisis: sin el área quemada, que el visor y el mapa pintan en una imagen con sus líneas
 *  (`map/burnedAreaImage.ts`): sus ~18.000 polígonos de Ávila-Madrid costaban ~0,8 s de teselar. En lon/lat, solo las
 *  capas con `contours.lonlat`, que tiene las mismas zonas, en el mismo orden, que `contours.pixel`. */
function buildGroups(analysis: Analysis, space: Space): BuiltGroup[] {
  const groups: BuiltGroup[] = []
  const layers = [...analysis.layers]
    .filter((l) => l.kind !== 'burned_area')
    .sort((a, b) => DRAW_ORDER.indexOf(a.kind) - DRAW_ORDER.indexOf(b.kind))
  for (const layer of layers) {
    if (layer.status !== 'ok' || !layer.contours) continue
    const drawn = space === 'pixel' ? layer.contours.pixel.features : layer.contours.lonlat?.features
    if (!drawn) continue
    for (const level of LEVEL_DRAW_ORDER) {
      const features = drawn.filter((f) => f.properties.level === level)
      if (features.length === 0) continue
      groups.push({
        id: `${layer.id}-${level}`,
        layerId: layer.id,
        kind: layer.kind,
        level,
        zones: features.flatMap((f) => zones(layer, f)),
      })
    }
  }
  return groups
}

/** Grupos que se dibujan con deck.gl, de abajo arriba: el humo y el fuego activo (DRAW_ORDER) y, dentro de cada capa,
 *  del nivel bajo al alto. Van todos, siempre: las capas apagadas y, si se pide, el nivel bajo, con `visible` a falso.
 *  Las que no aplican, no. */
export function levelGroups(
  analysis: Analysis,
  enabled: ReadonlySet<string>,
  hideLow: boolean,
  space: Space = 'pixel',
): LevelGroup[] {
  let built = GROUPS_BY_ANALYSIS.get(analysis)
  if (!built) GROUPS_BY_ANALYSIS.set(analysis, (built = {}))
  const groups = (built[space] ??= buildGroups(analysis, space))
  return groups.map((group) => ({
    ...group,
    visible: enabled.has(group.layerId) && !(hideLow && group.level === 'low'),
  }))
}

const FILL_STYLE = new FillStyleExtension({ proceduralPattern: true })
const DASH = new PathStyleExtension({ dash: true })
/** El nivel bajo solo enseña su contorno, pero se tiene que poder tocar por dentro: deck.gl 9.4 solo dibuja la cara
 *  del polígono, y solo hace picking en ella, con `filled`. Con este alfa la cara no se ve; el picking no lo mira. */
const PICK_ONLY_ALPHA = 1

/** El relleno de las zonas de un grupo, con la trama y el trazo de su nivel (R11 §5.1). */
function zoneLayer(group: LevelGroup) {
  const style = levelStyle(group.level)
  const color = KIND_COLOR[group.kind]
  const hatch: Hatch = group.kind === 'smoke' ? 'smoke' : 'hatch'
  return new PolygonLayer<Zone, FillStyleExtensionProps<Zone> & PathStyleExtensionProps<Zone>>({
    id: group.id,
    data: group.zones,
    getPolygon: (z) => z.polygon,
    visible: group.visible,
    filled: true,
    stroked: style.fill !== 'solid',
    getFillColor: [...color, style.fill === 'none' ? PICK_ONLY_ALPHA : FILL_ALPHA],
    getLineColor: [...color, 255],
    lineWidthUnits: 'pixels',
    getLineWidth: style.dashed ? 2 : 1,
    pickable: true,
    extensions: [FILL_STYLE, DASH],
    fillPatternEnabled: style.fill === 'hatch',
    fillPatternMapping: HATCH_MAPPING,
    fillPatternSizeUnits: 'pixels',
    getFillPattern: () => hatch,
    getDashArray: style.dashed ? [4, 3] : [0, 0],
    dashJustified: true,
  })
}

/** Las capas de deck.gl de los grupos, de abajo arriba, con la trama y el trazo de cada nivel: el fuego activo con
 *  «Niveles de confianza». Siempre las mismas capas con los mismos datos: encender o apagar solo cambia `visible`. */
export function zoneLayers(groups: LevelGroup[]) {
  return groups.map(zoneLayer)
}

// --- El área quemada bajo el puntero, en el visor -----------------------------------------

/** Una zona del área quemada con su caja en píxeles: izquierda, arriba, derecha y abajo. */
interface BoxedZone {
  zone: Zone
  box: [number, number, number, number]
}

/** Las zonas del área quemada de cada análisis, de arriba abajo (lo probable encima de lo posible y del nivel bajo),
 *  con sus cajas: se hacen la primera vez que se buscan. */
const BURNED_ZONES = new WeakMap<Analysis, BoxedZone[]>()

function burnedZones(analysis: Analysis): BoxedZone[] {
  let found = BURNED_ZONES.get(analysis)
  if (found) return found
  const layer = analysis.layers.find((l) => l.kind === 'burned_area' && l.status === 'ok')
  const features = layer?.contours?.pixel.features
  found =
    layer && features
      ? [...LEVEL_DRAW_ORDER].reverse().flatMap((level) =>
          features
            .filter((f) => f.properties.level === level)
            .flatMap((f) => zones(layer, f))
            .map((zone) => ({ zone, box: ringBox(zone.polygon[0] ?? []) })),
        )
      : []
  BURNED_ZONES.set(analysis, found)
  return found
}

/** La caja de un anillo en píxeles: izquierda, arriba, derecha y abajo. */
function ringBox(ring: [number, number][]): BoxedZone['box'] {
  const box: BoxedZone['box'] = [Infinity, Infinity, -Infinity, -Infinity]
  for (const [x, y] of ring) {
    box[0] = Math.min(box[0], x)
    box[1] = Math.min(box[1], y)
    box[2] = Math.max(box[2], x)
    box[3] = Math.max(box[3], y)
  }
  return box
}

/** Las zonas del área quemada que tienen dentro el punto (x, y), en píxeles de la imagen, de arriba abajo; con
 *  `hideLow`, sin las del nivel bajo. El visor la pinta en una imagen, sin polígonos que deck.gl pueda tocar, así que
 *  el tooltip las busca aquí: en su caja y, dentro, por par-impar con todos sus anillos (los huecos no cuentan). */
export function burnedZonesAt(analysis: Analysis, [x, y]: [number, number], hideLow: boolean): Zone[] {
  return burnedZones(analysis)
    .filter(({ zone, box: [left, top, right, bottom] }) => {
      if (x < left || x > right || y < top || y > bottom || (hideLow && zone.level === 'low')) return false
      let inside = false
      for (const ring of zone.polygon) {
        for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
          const [x1, y1] = ring[j]!
          const [x2, y2] = ring[i]!
          if (y1 > y !== y2 > y && x < x1 + ((y - y1) / (y2 - y1)) * (x2 - x1)) inside = !inside
        }
      }
      return inside
    })
    .map(({ zone }) => zone)
}
