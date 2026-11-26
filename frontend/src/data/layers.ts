import type { Analysis, Layer, LayerKind } from '@/api/types'

/** La capa de ese tipo del análisis, si se ha podido detectar (`status: 'ok'`); si no, null. */
export function okLayer(analysis: Analysis, kind: LayerKind): Layer | null {
  return analysis.layers.find((l) => l.kind === kind && l.status === 'ok') ?? null
}
