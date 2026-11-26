import { resolveAsset } from '@/api/client'

import { entryUrl, type GalleryEntry } from './entries'
import { useSummaries } from './summaries'

interface GalleryProps {
  entries: GalleryEntry[]
  selectedUrl: string | null
  onOpen: (url: string) => void
  /** Si se ve: entonces pide las cifras de los resultados que aún no se han abierto. */
  active?: boolean
}

/** El nombre del resultado sin la fecha, que va debajo: «Niebla (Huelva)». */
const placeOf = (entry: GalleryEntry) => entry.title.split(',')[0]?.trim() ?? entry.title

/** «26.07.2026», de las opciones con que se analizó, mientras no se sabe la hora. */
function dayOf(entry: GalleryEntry): string | null {
  const date = entry.options?.date
  return date ? date.split('-').reverse().join('.') : null
}

/** Los resultados precalculados (el plan B), en «Abrir un resultado o analizar un par»: cada uno con su miniatura (la
 *  True Color), cuándo se tomó, sus cifras si se saben y «abierto» en el que se ve. Se abren en la misma pantalla que
 *  un análisis en directo. */
export function Gallery({ entries, selectedUrl, onOpen, active = true }: GalleryProps) {
  const summaries = useSummaries(entries, active)
  if (entries.length === 0)
    return <p className="text-[12.5px] text-muted-foreground">Todavía no hay análisis.</p>
  return (
    <div>
      {entries.map((entry) => {
        const url = entryUrl(entry)
        const open = url === selectedUrl
        const summary = summaries.get(url)
        return (
          <button
            key={entry.slug}
            type="button"
            className="result"
            aria-current={open}
            title={entry.description}
            onClick={() => onOpen(url)}
          >
            {/* Los precalculados guardan la True Color en JPEG (`wildfire precompute`). */}
            <img src={resolveAsset(url, 'true_color.jpg')} alt="" loading="lazy" decoding="async" />
            <span className="min-w-0">
              <b>
                {placeOf(entry)}
                {open && <span className="tag">abierto</span>}
              </b>
              <small>{summary?.taken ?? dayOf(entry) ?? entry.description}</small>
              {summary && <small>{summary.figures}</small>}
            </span>
          </button>
        )
      })}
    </div>
  )
}
