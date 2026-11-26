import type { Layer } from '@/api/types'

/** Lo que se recuerda de un análisis entre consultas: si se midió en píxeles y si ya salió el aviso. */
export interface HectaresNotice {
  sawPixels: boolean
  shown: boolean
}

export const INITIAL_NOTICE: HectaresNotice = { sawPixels: false, shown: false }

/** Cuánto se ve el aviso, en milisegundos. */
export const NOTICE_MS = 8000

/**
 * El aviso "Ahora en hectáreas reales": sale en la consulta en que las medidas del mismo análisis pasan de
 * píxeles a hectáreas (situar en el mapa le ha dado la georreferencia) y una sola vez por análisis.
 */
export function nextHectaresNotice(state: HectaresNotice, layers: Layer[]): { state: HectaresNotice; show: boolean } {
  const unit = layers.find((layer) => layer.measures)?.measures?.area.unit
  if (unit === 'px2') return { state: { ...state, sawPixels: true }, show: false }
  const show = unit === 'ha' && state.sawPixels && !state.shown
  return { state: show ? { ...state, shown: true } : state, show }
}
