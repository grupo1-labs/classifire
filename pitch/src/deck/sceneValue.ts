import { useCallback, useEffect, useRef } from 'react'
import { DEFAULT_BLEND, useDeck, type SceneValue, type Slide } from './deck'
import { animate, frameNow, slideBlendProgress } from './timeline'

/** Un cambio de diapositiva en curso: el valor de antes y los segundos que han pasado. */
export interface Change {
  from: number
  elapsed: number
}

/**
 * Cuánto vale `value` en la diapositiva en el fotograma `frame`: lo que digan sus claves, o 0 si no
 * lo usa. Durante un cambio de diapositiva va desde el valor de antes hasta ese, en los segundos de
 * `blend` y con la misma curva que la cámara, salvo si la diapositiva lo corta (`cut`). Con
 * `cut: false` se funde aunque la diapositiva lo corte.
 */
export function sceneValue(slide: Slide, value: SceneValue, frame: number, change?: Change, { cut = true } = {}): number {
  const keys = slide.scene?.[value]
  const goal = keys ? animate(frame, keys) : 0
  if (!change || (cut && slide.cut?.includes(value))) return goal
  const k = slideBlendProgress(slide, change.elapsed, DEFAULT_BLEND)
  return change.from + (goal - change.from) * k
}

/**
 * `sceneValue` con los relojes de la presentación, para leerlo en cada fotograma (en `useFrame`).
 * Con `?f=` o `?t=` no hay fundido: da directamente el valor de la diapositiva. Con `cut: false`, se
 * funde aunque la diapositiva lo corte, como lo ya visto del barrido (sweep.ts).
 */
export function useSceneValue(value: SceneValue, { cut = true } = {}): () => number {
  const { slide, entry, playhead, frozen } = useDeck()
  const last = useRef(0)
  const change = useRef<{ from: number; at: number } | null>(null)
  useEffect(() => {
    change.current = { from: last.current, at: frameNow() }
  }, [entry])
  return useCallback(() => {
    const c = frozen ? null : change.current
    const elapsed = c ? (frameNow() - c.at) / 1000 : 0
    last.current = sceneValue(slide, value, playhead(), c ? { from: c.from, elapsed } : undefined, { cut })
    if (c && elapsed >= (slide.hold ?? 0) + (slide.blend ?? DEFAULT_BLEND)) change.current = null
    return last.current
  }, [slide, value, playhead, frozen, cut])
}
