import type { Analysis } from '@/api/types'

/** Una sola fuente de datos: un análisis se carga por URL, venga de la API
 *  (`/api/analyses/{id}/analysis.json`) o de la carpeta estática (`/results/<caso>/analysis.json`). */
export type Fetch = (input: string, init?: RequestInit) => Promise<Response>

export const POLL_MS = 1000
/** Sin cambios en este tiempo, la consulta deja de esperar a los extras (ADR 0008). */
export const STALL_MS = 60_000

/** Lo que trae una consulta: el análisis y su ETag (null si el servidor no lo da). */
interface Loaded {
  analysis: Analysis
  etag: string | null
}

/** Pide el análisis. Con `etag`, el que se tiene: si no ha cambiado, la API responde 304 sin cuerpo y aquí da null,
 *  sin bajarlo ni leerlo. `no-store`: el navegador no lo guarda ni contesta él el 304. */
async function fetchAnalysis(
  url: string,
  fetchFn: Fetch,
  signal?: AbortSignal,
  etag?: string | null,
): Promise<Loaded | null> {
  const headers = etag ? { 'If-None-Match': etag } : undefined
  const response = await fetchFn(url, { signal, cache: 'no-store', headers })
  if (etag && response.status === 304) return null
  if (!response.ok) throw new Error(`No se pudo cargar el análisis (${response.status}).`)
  return { analysis: (await response.json()) as Analysis, etag: response.headers?.get('ETag') ?? null }
}

export async function loadAnalysis(url: string, fetchFn: Fetch = fetch, signal?: AbortSignal): Promise<Analysis> {
  return (await fetchAnalysis(url, fetchFn, signal))!.analysis
}

export function hasPendingExtras(analysis: Analysis): boolean {
  return analysis.extras.some((extra) => extra.status === 'pending')
}

/** Carga el análisis y, mientras algún extra esté `pending`, lo vuelve a pedir cada `intervalMs`. Avisa con
 *  `onUpdate` solo cuando cambia: el visor rehace sus capas con cada aviso. Si en `stallMs` no cambia nada,
 *  se para y avisa con `stalled` ("sin respuesta"). Con el ETag de la API, una consulta sin cambios no baja ni lee el
 *  análisis; sin él, compara el texto, como antes. */
export async function followAnalysis(
  url: string,
  onUpdate: (analysis: Analysis, stalled: boolean) => void,
  {
    fetchFn = fetch,
    intervalMs = POLL_MS,
    stallMs = STALL_MS,
    now = Date.now,
    signal,
  }: { fetchFn?: Fetch; intervalMs?: number; stallMs?: number; now?: () => number; signal?: AbortSignal } = {},
): Promise<void> {
  let last: Analysis | null = null
  let lastText = ''
  let etag: string | null = null
  let changedAt = 0
  for (;;) {
    const loaded: Loaded | null = await fetchAnalysis(url, fetchFn, signal, last && etag).catch((e: unknown) => {
      // Con algo ya en pantalla, una consulta que falla (la red, un reinicio del servidor) no lo quita:
      // cuenta como "sin cambios".
      if (last === null || signal?.aborted) throw e
      return null
    })
    if (signal?.aborted) return
    if (loaded) {
      // Con ETag, uno distinto dice que ha cambiado; sin él, el texto.
      const text = loaded.etag ? '' : JSON.stringify(loaded.analysis)
      if (loaded.etag ? loaded.etag !== etag : text !== lastText) {
        lastText = text
        etag = loaded.etag
        changedAt = now()
        last = loaded.analysis
        onUpdate(loaded.analysis, false)
      }
    }
    const analysis = last!
    if (!hasPendingExtras(analysis)) return
    if (now() - changedAt >= stallMs) {
      onUpdate(analysis, true)
      return
    }
    await new Promise((resolve) => setTimeout(resolve, intervalMs))
    if (signal?.aborted) return
  }
}
