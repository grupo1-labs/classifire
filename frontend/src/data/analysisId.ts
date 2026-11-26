/** La huella de un par, calculada igual que `wildfire.pipeline.analysis_id`: sirve para encontrar
 *  el resultado precalculado del mismo par (plan B) aunque la API no responda. */
import type { ExternalSource } from '@/api/types'

/** Las fuentes externas en el orden del contrato, que es el de la huella. */
export const EXTERNAL_SOURCES: readonly ExternalSource[] = [
  'reference_library',
  'ems',
  'basemap',
  'settlements',
  'previous_scene',
]

/** Los valores por defecto de `AnalysisOptions` (los del formulario de la API en el contrato). */
export const DEFAULT_SWIR_COMPOSITE = 'B12-B8A-B04'
export const DEFAULT_MAIN_FIRE_ONLY = true

/** Las opciones que entran en la huella; las que faltan van con su valor por defecto. */
export interface HashedOptions {
  swirComposite?: string
  mainFireOnly?: boolean
  externalSources?: readonly ExternalSource[]
  /** AAAA-MM-DD */
  date?: string
}

/** Igual que `format_scale` de Python: "20" para 20.0 y "20.5" para 20.5. */
function formatScale(scaleM?: number): string {
  return scaleM === undefined ? '' : String(scaleM)
}

/** Igual que Python: "\0<nombre>=<valor>" por cada opción que no va por defecto, en el orden de
 *  `AnalysisOptions`; las fuentes, separadas por comas en el orden del contrato. */
function formatOptions({
  swirComposite = DEFAULT_SWIR_COMPOSITE,
  mainFireOnly = DEFAULT_MAIN_FIRE_ONLY,
  externalSources = [],
  date,
}: HashedOptions): string {
  const sources = EXTERNAL_SOURCES.filter((s) => externalSources.includes(s))
  const parts = [
    swirComposite !== DEFAULT_SWIR_COMPOSITE && `swir_composite=${swirComposite}`,
    // El `str` de un bool de Python.
    mainFireOnly !== DEFAULT_MAIN_FIRE_ONLY && `main_fire_only=${mainFireOnly ? 'True' : 'False'}`,
    sources.length > 0 && `external_sources=${sources.join(',')}`,
    date && `date=${date}`,
  ]
  return parts.filter(Boolean).map((p) => `\0${p}`).join('')
}

async function sha256(data: BufferSource): Promise<Uint8Array> {
  return new Uint8Array(await crypto.subtle.digest('SHA-256', data))
}

export async function computeAnalysisId(
  trueColor: ArrayBuffer,
  swir: ArrayBuffer,
  scaleM?: number,
  options: HashedOptions = {},
): Promise<string> {
  const prefix = new TextEncoder().encode('wildfire-v1\0')
  const scale = new TextEncoder().encode(formatScale(scaleM) + formatOptions(options))
  const parts = [prefix, await sha256(trueColor), await sha256(swir), scale]
  const all = new Uint8Array(parts.reduce((n, p) => n + p.length, 0))
  let offset = 0
  for (const p of parts) {
    all.set(p, offset)
    offset += p.length
  }
  const digest = await sha256(all)
  return Array.from(digest.slice(0, 8), (b) => b.toString(16).padStart(2, '0')).join('')
}
