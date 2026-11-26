/// <reference lib="webworker" />
/** Lee un análisis precalculado y lo resume (`summarize`), fuera del hilo de la página: el de Ávila-Madrid pesa 30 MB,
 *  y leerlo en la página la pararía. */
import type { Analysis } from '@/api/types'

import { summarize } from './summary'

self.onmessage = async (event: MessageEvent<{ url: string }>) => {
  const { url } = event.data
  try {
    const response = await fetch(url)
    if (!response.ok) throw new Error(String(response.status))
    const analysis = (await response.json()) as Analysis
    self.postMessage({ url, summary: summarize(analysis) })
  } catch {
    self.postMessage({ url, summary: null })
  }
}
