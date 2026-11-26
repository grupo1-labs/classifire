import { useEffect, useSyncExternalStore } from 'react'

import type { Analysis } from '@/api/types'
import { IS_STATIC } from '@/data/mode'

import { entryUrl, type GalleryEntry } from './entries'
import { type ResultSummary, summarize } from './summary'

/** Los resúmenes de los resultados, por la URL de su análisis: los de los análisis abiertos y, en el portátil, los
 *  que lee el worker al abrir «Abrir un resultado». Null: no se pudo leer. */
const summaries = new Map<string, ResultSummary | null>()
const asked = new Set<string>()
const listeners = new Set<() => void>()
let version = 0

function changed() {
  version++
  for (const listener of listeners) listener()
}

/** Guarda el resumen de un análisis abierto: así «Abrir un resultado» lo enseña sin volver a leerlo. */
export function rememberSummary(url: string, analysis: Analysis): void {
  summaries.set(url, summarize(analysis))
  changed()
}

let worker: Worker | null = null
/** Lo que falta por pedir al worker, y si está leyendo uno. */
const queue: string[] = []
let reading = false

function next() {
  const url = queue.shift()
  reading = url !== undefined
  if (url) worker?.postMessage({ url })
}

/** Pide al worker los resúmenes que faltan, de uno en uno: cada análisis leído ocupa su tamaño en memoria. En la URL
 *  pública no: serían 42 MB en el móvil. */
function ask(urls: string[]) {
  if (IS_STATIC || typeof Worker === 'undefined') return
  const missing = urls.filter((url) => !summaries.has(url) && !asked.has(url))
  if (!missing.length) return
  if (!worker) {
    worker = new Worker(new URL('./summaryWorker.ts', import.meta.url), { type: 'module' })
    worker.onmessage = (event: MessageEvent<{ url: string; summary: ResultSummary | null }>) => {
      // Un análisis abierto mientras tanto ya trae el suyo.
      if (!summaries.has(event.data.url)) summaries.set(event.data.url, event.data.summary)
      changed()
      next()
    }
  }
  for (const url of missing) asked.add(url)
  queue.push(...missing)
  if (!reading) next()
}

/** El resumen de cada resultado de la galería, si se sabe. Con `wanted`, pide los que faltan. */
export function useSummaries(entries: GalleryEntry[], wanted: boolean): Map<string, ResultSummary | null> {
  useSyncExternalStore(
    (listener) => {
      listeners.add(listener)
      return () => listeners.delete(listener)
    },
    () => version,
    () => version,
  )
  useEffect(() => {
    if (wanted) ask(entries.map(entryUrl))
  }, [entries, wanted])
  return summaries
}
