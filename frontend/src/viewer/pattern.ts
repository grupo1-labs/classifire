import type { ProceduralPatternMapping } from '@deck.gl/extensions'

import type { ContextKind } from '@/api/types'

/** Tramas procedurales, en píxeles de pantalla: se ven igual a cualquier zoom y no necesitan un atlas de imagen.
 *  `hatch`, la del nivel medio/posible (R11 §5.1). `smoke`, la de la zona potencialmente oculta: en el otro
 *  sentido y más fina, para que donde tapa lo posible salga una trama cruzada y lo posible se siga viendo (R11 §5.3). */
export const HATCH_MAPPING = {
  hatch: { type: 'hatch', angle: 45, strokeWidth: 2, gap: 4 },
  smoke: { type: 'hatch', angle: -45, strokeWidth: 1, gap: 5 },
} satisfies ProceduralPatternMapping

export type Hatch = keyof typeof HATCH_MAPPING

/** Las tramas de las capas de contexto: puntos el agua y una cuadrícula la ciudad, como sus manzanas. No son
 *  rayas, así que no se confunden con las del nivel posible, las del humo ni las de las zonas que se salvaron. */
export const CONTEXT_PATTERN = {
  water: { type: 'dots', radius: 1.2, gap: 4 },
  urban: { type: 'cross-hatch', angles: [0, 90], strokeWidth: 1, gap: 5 },
} satisfies Record<ContextKind, ProceduralPatternMapping[string]>
