import { useEffect, useRef, useState } from 'react'

import type { Step } from './steps'

/** Lo que dura cada paso al reproducir (`reproduce()` de la maqueta). */
const STEP_MS = 1700

/** La línea de tiempo del análisis abierto: el paso elegido (el de la imagen al abrir) y si se reproduce. */
export interface TimelineControl {
  steps: Step[]
  /** El paso elegido; -1 sin línea de tiempo. */
  index: number
  /** El paso elegido; null sin línea de tiempo. */
  step: Step | null
  playing: boolean
  /** Va al paso `index`, y para la reproducción. */
  go: (index: number) => void
  /** Va al paso anterior (-1) o al siguiente (+1), y para la reproducción. */
  move: (delta: -1 | 1) => void
  /** Reproduce, un paso cada 1,7 s hasta el último, o la para. Desde el último, vuelve a empezar. */
  toggle: () => void
}

interface State {
  /** La apertura del análisis: con cada una, la línea de tiempo vuelve a la imagen y se para. */
  seq: number
  /** El paso elegido; null, el de la imagen. */
  index: number | null
  playing: boolean
}

/** El paso elegido de `steps` y su reproducción, desde la imagen con cada apertura (`seq`). Cada cambio de paso, a mano o
 *  al reproducir, se avisa con `onStep`, con el paso nuevo. */
export function useTimeline(steps: Step[], seq: number, onStep?: (step: Step) => void): TimelineControl {
  const [state, setState] = useState<State>({ seq, index: null, playing: false })
  const imageIndex = Math.max(0, steps.findIndex((s) => s.kind === 'image'))
  const last = steps.length - 1
  const mine = state.seq === seq ? state : { seq, index: null, playing: false }
  const index = steps.length ? Math.min(mine.index ?? imageIndex, last) : -1
  const playing = mine.playing && last > 0
  const clamp = (i: number) => Math.max(0, Math.min(last, i))

  /** Va al paso `next` (reproduciendo o no) y, si cambia, lo avisa. */
  function goTo(next: number, play: boolean) {
    setState({ seq, index: next, playing: play })
    if (next !== index) onStep?.(steps[next]!)
  }

  // Al reproducir, el paso siguiente cada 1,7 s, con el estado del último pintado; en el último, se para.
  const advance = useRef(() => {})
  advance.current = () => {
    const next = clamp(index + 1)
    goTo(next, next < last)
  }
  useEffect(() => {
    if (!playing) return
    const timer = setInterval(() => advance.current(), STEP_MS)
    return () => clearInterval(timer)
  }, [playing, seq])

  return {
    steps,
    index,
    step: steps[index] ?? null,
    playing,
    go: (i) => goTo(clamp(i), false),
    move: (delta) => goTo(clamp(index + delta), false),
    toggle: () => (playing ? goTo(index, false) : goTo(index >= last ? 0 : index, last > 0)),
  }
}
