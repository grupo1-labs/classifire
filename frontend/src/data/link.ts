import { IS_STATIC } from '@/data/mode'
import { entryUrl, findOfficial, type GalleryEntry } from '@/gallery/entries'

/** El parámetro de la dirección con el `slug` del resultado precalculado que abrir: `?resultado=<slug>`. */
const PARAM = 'resultado'

/** Lo que pide el enlace con que se carga la app (`search`, p. ej., `?resultado=<slug>`): la URL del resultado
 *  precalculado que abrir o, si su `slug` no está en la galería, la línea que lo dice. En la URL pública
 *  (`isPublic`), sin parámetro, el par oficial si la galería lo tiene: el QR apunta a la raíz. */
export function openFromLink(
  search: string,
  entries: GalleryEntry[],
  isPublic = IS_STATIC,
): { url?: string; notice?: string } {
  const slug = new URLSearchParams(search).get(PARAM)
  if (!slug) {
    const official = isPublic ? findOfficial(entries) : undefined
    return official ? { url: entryUrl(official) } : {}
  }
  // Sin índice, o si no se pudo leer, la galería está vacía: no hay lista a la que mandar.
  if (!entries.length) return { notice: `No se puede abrir «${slug}»: no hay análisis disponibles.` }
  const entry = entries.find((e) => e.slug === slug)
  if (!entry) return { notice: `No hay ningún análisis «${slug}»: elige uno de la lista.` }
  return { url: entryUrl(entry) }
}

/** La dirección de la página (`href`) tras abrir el análisis de `url`: con el `slug` si es un resultado
 *  precalculado de la galería, así que recargarla o compartirla abre lo mismo, y sin él si no lo es. */
export function linkFor(href: string, url: string, entries: GalleryEntry[]): string {
  const address = new URL(href)
  const entry = entries.find((e) => entryUrl(e) === url)
  if (entry) address.searchParams.set(PARAM, entry.slug)
  else address.searchParams.delete(PARAM)
  return address.href
}
