import type { ExternalSource } from '@/api/types'
import { RESULTS_BASE } from '@/data/mode'
import type { Fetch } from '@/data/source'

/** Una entrada del índice que escribe `wildfire precompute` (frontend/public/results/index.json). */
export interface GalleryEntry {
  slug: string
  title: string
  description: string
  id: string
  path: string
  /** Un par oficial del reto (data/reto/): van los primeros, y el principal, el primero de todos. Falta en los
   *  índices de antes. */
  official?: boolean
  /** Las opciones con que se analizó, las mismas que entran en su huella. Falta en los índices de antes. */
  options?: PairOptions
}

/** Las opciones de un par en el índice, como las escribe `wildfire precompute`. */
export interface PairOptions {
  scale_m: number | null
  swir_composite: string
  main_fire_only: boolean
  external_sources: ExternalSource[]
  /** AAAA-MM-DD */
  date: string | null
}

export async function loadGallery(fetchFn: Fetch = fetch): Promise<GalleryEntry[]> {
  const response = await fetchFn(`${RESULTS_BASE}index.json`, { cache: 'no-cache' })
  if (!response.ok) return []
  const body = (await response.json()) as { results?: GalleryEntry[] }
  return body.results ?? []
}

export function entryUrl(entry: GalleryEntry): string {
  return `${RESULTS_BASE}${entry.path}`
}

/** El par oficial principal, si la galería tiene pares oficiales: el primero (Ávila-Madrid). Es el que abre la
 *  raíz de la URL pública y el que pone sus opciones en el formulario. */
export function findOfficial(entries: GalleryEntry[]): GalleryEntry | undefined {
  return entries.find((entry) => entry.official)
}
