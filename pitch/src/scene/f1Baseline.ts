import { OFFICIAL_PAIR_SLUG } from '../app/appLink'
import type { Analysis } from './analysisLayers'

// La cifra de la diapositiva de resultados: cuánto coincide nuestra área quemada con la de Copernicus EMS
// del 26 jul. No se calcula aquí: es la IoU que mide la aceptación con los pares oficiales y
// guarda en su línea base. Mientras esa línea base no exista, la diapositiva sale sin la cifra.

/** Una fila de la línea base de un par: su IoU, su error de área y su área quemada. */
export type BaselineRow = Partial<Record<'iou' | 'area_err_pct' | 'burned_ha', number>>

/** Dónde la deja la aceptación con los pares oficiales. */
export const BASELINE_FILE = 'backend/tests/baselines/oficiales.json'

/**
 * La línea base de los pares oficiales, tal como la deja la aceptación (alias `@baselines`), o undefined si aún
 * no existe. Con glob y no con import: si falta, la diapositiva sale sin la cifra en vez de no compilar.
 */
export const [OFFICIAL_BASELINE] = Object.values(
  import.meta.glob<Record<string, BaselineRow>>('@baselines/oficiales.json', { eager: true, import: 'default' }),
)

/**
 * La fila del par que pinta la diapositiva: la del par oficial principal, por su `slug`. Si la aceptación la llama
 * de otro modo, se cambia aquí.
 */
export const BASELINE_ROW = OFFICIAL_PAIR_SLUG

/** Dos áreas a menos de 0,02 ha son el mismo recuento de píxeles (medio píxel de 20 m; de los de 12 m del par oficial, uno). */
const SAME_COUNT_HA = 0.02

/**
 * La IoU frente a EMS de esa fila, o null si no es la de lo que pinta la diapositiva. Lo es si su área
 * quemada en toda la imagen (`burned_ha`, la huella de lo que midió la aceptación) es la del análisis, al
 * píxel: otro detector u otro par dan otra.
 */
export function drawnIou(baseline: Record<string, BaselineRow> | undefined, analysis: Analysis): number | null {
  const row: BaselineRow = baseline?.[BASELINE_ROW] ?? {}
  const drawnHa = analysis.layers.find((l) => l.kind === 'burned_area')?.measures?.area.value
  if (row.iou === undefined || row.burned_ha === undefined || drawnHa === undefined) return null
  return Math.abs(drawnHa - row.burned_ha) < SAME_COUNT_HA ? row.iou : null
}
