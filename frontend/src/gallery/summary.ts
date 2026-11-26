/** Lo que dice de cada resultado «Abrir un resultado o analizar un par»: cuándo se tomó la imagen y sus cifras.
 *  El índice de la galería no las trae: salen del análisis. */
import type { Analysis } from '@/api/types'
import { okLayer } from '@/data/layers'
import { detectsFire } from '@/map/zones'
import { formatNumber } from '@/measures/format'
import { about } from '@/panel/communique'
import { imageTime } from '@/shell/imageTime'

export interface ResultSummary {
  /** «26.07.2026 · 13:15 h. pen.», o null sin fecha. */
  taken: string | null
  /** «≈ 31.500 ha quemadas · fuego 185 ha · 60 núcleos», o por qué no las hay. */
  figures: string
}

export function summarize(analysis: Analysis): ResultSummary {
  const when = imageTime(analysis)
  const taken = when ? (when.clock ? `${when.day} · ${when.clock} h. pen.` : when.day) : null
  const burned = okLayer(analysis, 'burned_area')?.measures?.area
  if (!detectsFire(analysis)) return { taken, figures: 'sin incendio detectado' }
  if (!burned || burned.unit !== 'ha') return { taken, figures: 'sin escala: sin hectáreas' }
  const fire = okLayer(analysis, 'active_fire')?.measures?.area
  const settlements = analysis.nearby?.settlements.length
  const parts = [
    `${burned.bound === 'lower' ? '≥' : '≈'} ${about(burned.value)} ha quemadas`,
    fire?.unit === 'ha' && `fuego ${about(fire.value)} ha`,
    settlements != null && `${formatNumber(settlements)} ${settlements === 1 ? 'núcleo' : 'núcleos'}`,
  ]
  return { taken, figures: parts.filter(Boolean).join(' · ') }
}
