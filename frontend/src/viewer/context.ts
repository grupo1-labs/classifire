/** Las capas de contexto: el agua y la ciudad, lo que no marcamos como quemado y por qué. Se
 *  dibujan igual en el visor, en píxeles, y en el mapa, en lon/lat. */
import type { Layer } from '@deck.gl/core'
import { FillStyleExtension, type FillStyleExtensionProps } from '@deck.gl/extensions'
import { PolygonLayer } from '@deck.gl/layers'

import type { Analysis, ContextKind } from '@/api/types'

import type { Space } from './layers'
import { CONTEXT_PATTERN } from './pattern'
import { DATA_COLOR, DATA_FILL } from './styles'

type Polygon = [number, number][][]

const FILL_STYLE = new FillStyleExtension({ proceduralPattern: true })

/** Cada capa de contexto, en el orden de «Capas» y de la leyenda: su nombre y lo que la leyenda dice tras él. La ciudad
 *  no dice «no se marca como quemada»: el análisis no la usa, así que solo puede decir de dónde sale. */
export const CONTEXT_LABEL: Record<ContextKind, { name: string; legend: string }> = {
  water: { name: 'Agua', legend: 'no se marca como quemada' },
  urban: { name: 'Ciudad', legend: '© colaboradores de OpenStreetMap' },
}

/** Las capas de contexto, de abajo arriba y en el orden de «Capas» y de la leyenda. */
export const CONTEXT_KINDS = Object.keys(CONTEXT_LABEL) as ContextKind[]

/** Los polígonos de una capa de contexto en un espacio, si el análisis la trae y aplica. */
function contextPolygons(analysis: Analysis, kind: ContextKind, space: Space): Polygon[] | null {
  const layer = analysis.context_layers?.find((c) => c.kind === kind && c.status === 'ok')
  const shape = space === 'pixel' ? layer?.pixel : layer?.lonlat
  return shape && shape.coordinates.length > 0 ? (shape.coordinates as Polygon[]) : null
}

/** Las capas de contexto que se pueden dibujar en un espacio, en el orden de «Capas». Sin georreferencia, ninguna en el
 *  mapa; un análisis guardado antes del contrato 1.9.0 no trae ninguna. */
export function availableContextKinds(analysis: Analysis, space: Space): ContextKind[] {
  return CONTEXT_KINDS.filter((kind) => contextPolygons(analysis, kind, space) !== null)
}

/** Las capas de deck.gl de las capas de contexto encendidas (`contextShown`), de abajo arriba: su trama
 *  (`CONTEXT_PATTERN`) y una línea fina, en su color, sin tooltip, que es de las zonas del análisis. En el visor van
 *  debajo de todo lo del incendio. En el mapa, deck.gl pinta después que MapLibre: quedan encima de la imagen del
 *  área quemada y de la línea del perímetro del incendio, y debajo del área nueva, el humo y el fuego. Las apagadas
 *  no tienen capa: la ciudad de Ávila-Madrid son miles de polígonos, y teselarla oculta al abrir bloquearía la página
 *  (al encenderla, 0,3 s). */
export function contextLayers(
  analysis: Analysis,
  space: Space,
  contextShown: Partial<Record<ContextKind, boolean>>,
): Layer[] {
  return CONTEXT_KINDS.flatMap((kind) => {
    const data = contextShown[kind] ? contextPolygons(analysis, kind, space) : null
    if (!data) return []
    return new PolygonLayer<Polygon, FillStyleExtensionProps<Polygon>>({
      id: `context-${kind}-${space}`,
      data,
      getPolygon: (p) => p,
      filled: true,
      stroked: true,
      getFillColor: [...DATA_COLOR[kind], DATA_FILL[kind].alpha],
      getLineColor: [...DATA_COLOR[kind], 255],
      lineWidthUnits: 'pixels',
      getLineWidth: 1,
      pickable: false,
      extensions: [FILL_STYLE],
      fillPatternEnabled: true,
      fillPatternMapping: CONTEXT_PATTERN,
      fillPatternSizeUnits: 'pixels',
      getFillPattern: () => kind,
    })
  })
}
