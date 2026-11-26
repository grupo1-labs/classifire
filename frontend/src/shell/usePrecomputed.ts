import { useEffect, useMemo, useState } from 'react'

import type { Analysis } from '@/api/types'
import { loadPrecomputedLayers, type PrecomputedLayers } from '@/capas'
import type { GalleryEntry } from '@/gallery'

/** Las capas precalculadas del análisis abierto: las carreteras afectadas, la propagación potencial y los días
 *  anteriores, de `public/capas/<slug>/`. El par se busca en la galería por la huella del análisis, así que también
 *  llegan a un análisis en directo del mismo par con las mismas opciones. Las que salen de otro análisis (otro
 *  `analysis_id`: la galería se rehízo sin volver a precalcularlas) no se usan. Null mientras cargan o si el par no
 *  está en la galería. */
export function usePrecomputed(analysis: Analysis | null, gallery: GalleryEntry[]): PrecomputedLayers | null {
  const slug = (analysis && gallery.find((e) => e.id === analysis.id)?.slug) ?? null
  const [loaded, setLoaded] = useState<{ slug: string; layers: PrecomputedLayers } | null>(null)

  useEffect(() => {
    if (!slug) return
    let alive = true
    void loadPrecomputedLayers(slug).then((layers) => {
      if (alive) setLoaded({ slug, layers })
    })
    return () => {
      alive = false
    }
  }, [slug])

  const id = analysis?.id
  return useMemo(() => {
    if (!slug || !id || loaded?.slug !== slug) return null
    const { roads, wind, propagation, timeline } = loaded.layers
    const own = <T extends { analysis_id: string }>(layer: T | null) => (layer?.analysis_id === id ? layer : null)
    return { roads: own(roads), wind: own(wind), propagation: own(propagation), timeline }
  }, [slug, id, loaded])
}
