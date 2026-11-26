import { use } from 'react'
import type { Analysis } from './analysisLayers'

// El análisis que pinta la escena: el del par oficial principal (Ávila-Madrid, 26 jul), el mismo que abre la app de
// detrás (`OFFICIAL_PAIR_SLUG`, en app/appLink.ts), llevado a la cuadrícula de la escena por pitch/scripts/analisis.py.
// Si se recalcula el precalculado del par oficial, se vuelve a pasar ese script. Se descarga una vez y lo comparten
// la escena y la capa HTML.

/** Lo que deja pitch/scripts/analisis.py en public/. */
const ANALYSIS_URL = '/analisis-26jul.json'

let request: Promise<Analysis> | null = null

/** El análisis del 26 jul, descargado una vez. */
export function loadAnalysis(): Promise<Analysis> {
  request ??= fetch(ANALYSIS_URL).then((response) => {
    if (!response.ok) throw new Error(`No se pudo leer ${ANALYSIS_URL}: ${response.status}`)
    return response.json() as Promise<Analysis>
  })
  return request
}

/** El análisis del 26 jul. Suspende hasta que llega: va dentro de un `<Suspense>`. */
export function useAnalysis(): Analysis {
  return use(loadAnalysis())
}
