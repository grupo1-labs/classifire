import type { ExternalSource, Extra } from '@/api/types'

import { formatSeconds } from './format'

/** Cómo se llama cada extra en la web y qué se dice mientras está pendiente. El que no esté aquí sale
 *  con su nombre del contrato. */
export const EXTRA_LABEL: Record<string, { name: string; pending: string }> = {
  registration: { name: 'Situar en el mapa', pending: 'Situando en el mapa…' },
  map_images: { name: 'Imágenes del mapa', pending: 'Preparando las imágenes del mapa…' },
  nearby: { name: 'Qué hay cerca', pending: 'Midiendo qué hay cerca del frente activo…' },
  urban: { name: 'Ciudad', pending: 'Marcando la ciudad sobre la imagen…' },
  new_burned_area: { name: 'Área nueva', pending: 'Midiendo el área nueva desde la escena anterior…' },
  smoke_free: { name: 'Imagen sin humo', pending: 'Reconstruyendo el suelo bajo el humo…' },
}

const SOURCE_LABEL: Record<ExternalSource, string> = {
  reference_library: 'biblioteca de referencia',
  ems: 'Copernicus EMS',
  basemap: 'fondo de mapa',
  settlements: 'núcleos de población',
  previous_scene: 'escena anterior',
}

/** Un extra en una línea, con su estado y su motivo. `stalled`: la consulta dejó de esperar. */
export function extraLine(extra: Extra, stalled = false): string {
  const label = EXTRA_LABEL[extra.name]
  const name = label?.name ?? extra.name
  const reason = extra.reason ? `: ${extra.reason}` : ''
  switch (extra.status) {
    case 'pending':
      return stalled ? `${name}: sin respuesta` : (label?.pending ?? `${name}…`)
    case 'done':
      if (extra.reason) return `${name}: hecho; ${extra.reason}`
      return extra.seconds == null ? `${name}: hecho` : `${name}: hecho en ${formatSeconds(extra.seconds)}`
    case 'not_applicable':
      return `${name}: no aplica${reason}`
    case 'failed':
      return `${name}: ha fallado${reason}`
  }
}

/** Las fuentes externas permitidas, en castellano. */
export function sourcesText(sources: ExternalSource[] | undefined): string {
  if (!sources?.length) return 'ninguna'
  return new Intl.ListFormat('es', { type: 'conjunction' }).format(sources.map((s) => SOURCE_LABEL[s]))
}
