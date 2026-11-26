import type { Analysis, LayerKind, Level, Measure, Reason } from '@/api/types'
import { cumulativeLevelLabels, formatNumber, KIND_LABEL } from '@/measures/format'
import { DRAW_ORDER, LEVEL_DRAW_ORDER } from '@/viewer/styles'

type Position = [number, number]

/** Un área en hectáreas, a 0,01 ha, con su horquilla. */
export interface AreaProperties {
  area_ha: number
  area_min_ha: number
  area_max_ha: number
}

/** Un nivel de una capa: la zona de ese nivel y los más seguros, con su área acumulada (`by_level`). */
export interface LevelProperties extends AreaProperties {
  layer: LayerKind
  level: Level
  /** Como en el panel: "Área quemada: probable o posible". */
  label: string
  reasons: Reason[]
}

export interface LevelFeature {
  type: 'Feature'
  geometry: { type: 'MultiPolygon'; coordinates: Position[][][] }
  properties: LevelProperties
}

/** Un trozo de los que lista el contrato (los más grandes), en su centro. */
export interface ComponentProperties extends AreaProperties {
  layer: LayerKind
  /** "Área quemada: trozo 1 de 513": su puesto, de mayor a menor, entre todos los de la capa. */
  label: string
}

export interface ComponentFeature {
  type: 'Feature'
  geometry: { type: 'Point'; coordinates: Position }
  properties: ComponentProperties
}

export interface AnalysisGeoJson {
  type: 'FeatureCollection'
  /** Los datos del análisis, en un miembro ajeno (RFC 7946, §6.1): viajan con el archivo, aunque un SIG no los
   *  enseñe. */
  analysis: {
    id: string
    /** La fecha de la imagen (AAAA-MM-DD), si alguien la sabe. */
    acquisition_date: string | null
    georeference: Pick<NonNullable<Analysis['georeference']>, 'source' | 'residual_m'>
  }
  features: Array<LevelFeature | ComponentFeature>
}

/** Un nivel cuenta también los más seguros: su rango en `LEVEL_DRAW_ORDER` es mayor o igual. */
const rank = (level: Level) => LEVEL_DRAW_ORDER.indexOf(level)

/** El doble del área con signo de un anillo cerrado (Gauss): positiva en sentido antihorario. Va con los vértices
 *  relativos al primero, para no restar productos grandes en anillos de un píxel. */
function twiceSignedArea(ring: Position[]): number {
  const [x0, y0] = ring[0]!
  let sum = 0
  for (let i = 1; i < ring.length - 1; i++) {
    const [x1, y1] = ring[i]!
    const [x2, y2] = ring[i + 1]!
    sum += (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
  }
  return sum
}

/** Los anillos como pide RFC 7946 (§3.1.6): el exterior en sentido antihorario y los agujeros en sentido horario.
 *  Los contornos en lon/lat del contrato salen al revés, porque la imagen va con la y hacia abajo. */
function rightHand(polygon: Position[][]): Position[][] {
  return polygon.map((ring, i) => (twiceSignedArea(ring) > 0 === (i === 0) ? ring : [...ring].reverse()))
}

/** Lo que el contrato trae siempre que hay georreferencia, y sus tipos dejan nulo porque valen también sin ella. Si
 *  falta, el GeoJSON saldría a medias: falla en voz alta. */
function required<T>(value: T | null | undefined, what: string): T {
  if (value === null || value === undefined) throw new Error(`el análisis no trae ${what}`)
  return value
}

/** A 0,01 ha (100 m²): el área de un píxel por su recuento arrastra ruido de coma flotante (435,96000000000004). */
const centi = (value: number) => Math.round(value * 100) / 100

function areaProperties(area: Measure): AreaProperties {
  const [min, max] = required(area.range, 'la horquilla de un área')
  if (area.unit !== 'ha') throw new Error(`un área no está en hectáreas, sino en ${area.unit}`)
  return { area_ha: centi(area.value), area_min_ha: centi(min), area_max_ha: centi(max) }
}

/** El resultado en GeoJSON (RFC 7946), para abrirlo en un SIG. Por capa, de abajo arriba como en el mapa: una feature
 *  por nivel, del menos seguro al más seguro, y un punto por cada trozo que lista el contrato.
 *
 *  La geometría de un nivel junta, tal cual, los polígonos de sus zonas: el navegador no sabe unirlos. Con varias
 *  zonas, se tocan y, donde forman un tablero de ajedrez, se solapan hasta medio píxel, así que GEOS no la da por
 *  válida ("Web", dice cómo repararla en QGIS). */
export function analysisGeoJson(analysis: Analysis): AnalysisGeoJson {
  const geo = required(analysis.georeference, 'la georreferencia')
  const layers = [...analysis.layers].sort((a, b) => DRAW_ORDER.indexOf(a.kind) - DRAW_ORDER.indexOf(b.kind))
  const features: AnalysisGeoJson['features'] = []
  for (const layer of layers) {
    if (layer.status !== 'ok') continue // no aplica: no tiene zonas
    const zones = required(layer.contours?.lonlat, 'los contornos en lon/lat').features
    const measures = required(layer.measures, 'las medidas de una capa')
    const byLevel = measures.by_level
    const labels = cumulativeLevelLabels(layer.kind, byLevel.map((item) => item.level))
    // Del menos seguro, que contiene a los demás, al más seguro: en un SIG, cada uno se dibuja encima del anterior.
    for (const [i, item] of [...byLevel.entries()].reverse()) {
      const included = zones.filter((z) => rank(z.properties.level) >= rank(item.level))
      features.push({
        type: 'Feature',
        geometry: { type: 'MultiPolygon', coordinates: included.flatMap((z) => z.geometry.coordinates.map(rightHand)) },
        properties: {
          layer: layer.kind,
          level: item.level,
          label: `${KIND_LABEL[layer.kind]}: ${labels[i]}`,
          ...areaProperties(item.area),
          reasons: [...new Set(included.flatMap((z) => z.properties.reasons))],
        },
      })
    }
    for (const [i, component] of measures.components.entries()) {
      const center = required(component.centroid_lonlat, 'el centro en lon/lat de un trozo')
      features.push({
        type: 'Feature',
        geometry: { type: 'Point', coordinates: center },
        properties: {
          layer: layer.kind,
          label: `${KIND_LABEL[layer.kind]}: trozo ${i + 1} de ${formatNumber(measures.component_count)}`,
          ...areaProperties(component.area),
        },
      })
    }
  }
  return {
    type: 'FeatureCollection',
    analysis: {
      id: analysis.id,
      acquisition_date: analysis.acquisition_date?.value ?? null,
      georeference: { source: geo.source, residual_m: geo.residual_m },
    },
    features,
  }
}
