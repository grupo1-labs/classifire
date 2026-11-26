import { useEffect, useState } from 'react'

import type { Analysis } from '@/api/types'

import { followAnalysis } from './source'

interface State {
  url: string | null
  seq: number
  analysis: Analysis | null
  error: string | null
  /** Quedan extras `pending`, pero la consulta se paró: llevaba demasiado sin cambios. */
  stalled: boolean
}

/** El análisis de una URL, al día mientras lleguen extras. `url = null`: nada cargado. `seq` cuenta las
 *  aperturas: con uno nuevo, la misma URL se carga otra vez (un par subido de nuevo, un reintento tras un error). */
export function useAnalysis(url: string | null, seq: number): State {
  const [state, setState] = useState<State>({ url: null, seq: 0, analysis: null, error: null, stalled: false })
  useEffect(() => {
    if (!url) return
    const controller = new AbortController()
    followAnalysis(url, (analysis, stalled) => setState({ url, seq, analysis, error: null, stalled }), {
      signal: controller.signal,
    }).catch((e: unknown) => {
      if (!controller.signal.aborted)
        setState({ url, seq, analysis: null, error: e instanceof Error ? e.message : String(e), stalled: false })
    })
    return () => controller.abort()
  }, [url, seq])
  return state.url === url && state.seq === seq ? state : { url, seq, analysis: null, error: null, stalled: false }
}
