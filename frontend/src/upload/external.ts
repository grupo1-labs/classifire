import type { ExternalSource } from '@/api/types'
import {
  DEFAULT_MAIN_FIRE_ONLY,
  DEFAULT_SWIR_COMPOSITE,
  EXTERNAL_SOURCES,
  computeAnalysisId,
  type HashedOptions,
} from '@/data/analysisId'
import type { GalleryEntry, PairOptions } from '@/gallery/entries'

/** Lo que el formulario declara además del par: la escala y las opciones del análisis. */
export interface Declared {
  /** Los metros por píxel como se escriben (ver `parseScale`), o '' si no se saben. */
  scaleText: string
  swirComposite: string
  mainFireOnly: boolean
  /** "Datos externos" las permite todas o ninguna; el par oficial puede traer otras. */
  externalSources: readonly ExternalSource[]
  /** La fecha de la imagen (AAAA-MM-DD, la de `<input type="date">`), o '' si no se sabe. */
  date: string
}

/** Lo que el formulario trae puesto si la galería no tiene par oficial: las opciones por defecto del análisis,
 *  pero con «Datos externos» encendido, porque los mentores los permiten (ADR 0011). La CLI y la API siguen sin
 *  ninguno por defecto. */
export const FORM_DEFAULTS: Declared = {
  scaleText: '',
  swirComposite: DEFAULT_SWIR_COMPOSITE,
  mainFireOnly: DEFAULT_MAIN_FIRE_ONLY,
  externalSources: EXTERNAL_SOURCES,
  date: '',
}

/** Lo que el formulario trae puesto: las opciones del par oficial principal, si la galería lo tiene, menos la
 *  fecha, que es de cada imagen y sale del nombre de sus archivos (`dateFromNames`). Son las mismas con que el
 *  precálculo analizó los pares oficiales, así que el análisis en directo de cualquiera de ellos es el mismo. */
export function declaredFrom(official: GalleryEntry | undefined): Declared {
  return official?.options ? { ...declaredOf(official.options), date: '' } : FORM_DEFAULTS
}

/** Las opciones de un resultado precalculado, como las del formulario. */
function declaredOf(options: PairOptions): Declared {
  return {
    scaleText: options.scale_m === null ? '' : String(options.scale_m),
    swirComposite: options.swir_composite,
    mainFireOnly: options.main_fire_only,
    externalSources: EXTERNAL_SOURCES.filter((s) => options.external_sources.includes(s)),
    date: options.date ?? '',
  }
}

/** La fecha de la imagen según el nombre de sus archivos (AAAA-MM-DD), o '' si ninguno la trae. Es la que pone
 *  Copernicus Browser al principio de lo que exporta, como en los pares oficiales
 *  (`2026-08-08-00_00_2026-08-08-23_59_Sentinel-2_L2A_True_color.jpg`). Vale la del primero que la trae. */
export function dateFromNames(names: readonly string[]): string {
  for (const name of names) {
    const date = /^\d{4}-\d{2}-\d{2}(?!\d)/.exec(name)?.[0]
    if (!date) continue
    // Una fecha que no existe (p. ej., 2026-02-30) haría fallar el análisis en directo: el calendario la pasa a
    // otro día.
    const day = Date.UTC(Number(date.slice(0, 4)), Number(date.slice(5, 7)) - 1, Number(date.slice(8, 10)))
    if (new Date(day).toISOString().startsWith(date)) return date
  }
  return ''
}

/** Los campos de la API para lo declarado, menos la escala; lo que va por defecto no se manda. */
export function declaredFields({ swirComposite, mainFireOnly, externalSources, date }: Declared): [string, string][] {
  const fields: [string, string][] = []
  if (swirComposite !== DEFAULT_SWIR_COMPOSITE) fields.push(['swir_composite', swirComposite])
  if (mainFireOnly !== DEFAULT_MAIN_FIRE_ONLY) fields.push(['main_fire_only', String(mainFireOnly)])
  for (const source of externalSources) fields.push(['external_sources', source])
  if (date) fields.push(['date', date])
  return fields
}

/** Lo declarado que entra en la huella, menos la escala, para encontrar el precalculado (plan B). */
export function hashedOptions({ swirComposite, mainFireOnly, externalSources, date }: Declared): HashedOptions {
  return { swirComposite, mainFireOnly, externalSources, date: date || undefined }
}

/** El resultado precalculado de este par, si lo hay: el plan B de la demo. Es el primero de la galería cuya huella
 *  es la de los dos archivos con las opciones con que se calculó, así que lo encuentra aunque en el formulario se
 *  haya cambiado alguna. Un resultado sin opciones en el índice no se puede encontrar. */
export async function findPrecomputed(
  entries: GalleryEntry[],
  trueColor: ArrayBuffer,
  swir: ArrayBuffer,
): Promise<GalleryEntry | undefined> {
  for (const entry of entries) {
    if (!entry.options) continue
    const scale = entry.options.scale_m ?? undefined
    if ((await computeAnalysisId(trueColor, swir, scale, hashedOptions(declaredOf(entry.options)))) === entry.id) {
      return entry
    }
  }
  return undefined
}
