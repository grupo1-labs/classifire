import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { DeckContext, type Slide } from './deck'
import { deckKey } from './keys'
import { FPS, frameNow } from './timeline'

function indexFromHash(slides: readonly Slide[]): number {
  const found = slides.findIndex((s) => s.id === decodeURIComponent(location.hash.slice(1)))
  return Math.max(found, 0)
}

/** `?f=120` congela el tramo en ese fotograma; `?f=start` y `?f=end`, en el primero o el último de la diapositiva. */
function frozenFrame(slide: Slide): number | null {
  const f = new URLSearchParams(location.search).get('f')
  if (f === null) return null
  if (f === 'start') return slide.frames[0]
  if (f === 'end') return slide.frames[1]
  return Number.isFinite(Number(f)) ? Number(f) : null
}

/** `?t=30` congela el reloj de ambiente en el segundo 30. Con `?f=` y sin `?t=`, en el 0. */
function frozenTime(): number | null {
  const params = new URLSearchParams(location.search)
  const t = Number(params.get('t'))
  if (params.has('t') && Number.isFinite(t)) return t
  return params.has('f') ? 0 : null
}

export function DeckProvider({ slides, children }: { slides: readonly Slide[]; children: ReactNode }) {
  const [index, setIndex] = useState(() => indexFromHash(slides))
  const [free, setFree] = useState(false)
  const [stats, setStats] = useState(false)
  const startedAt = useRef(frameNow())
  const enteredAt = useRef(frameNow())
  const slide = slides[index] ?? slides[0]
  if (!slide) throw new Error('La presentación no tiene diapositivas')

  // Cuenta las veces que se entra en una diapositiva: la cámara y los valores de escena se funden desde lo
  // de antes también cuando se vuelve a entrar en la misma (Inicio en la portada).
  const [entry, setEntry] = useState(0)
  const go = useCallback(
    (next: number, restart = false) => {
      const clamped = Math.min(Math.max(next, 0), slides.length - 1)
      if (clamped === index && !restart) return
      enteredAt.current = frameNow()
      setIndex(clamped)
      setEntry((n) => n + 1)
    },
    [index, slides.length],
  )

  const frozen = frozenFrame(slide)
  const playhead = useCallback(() => {
    if (frozen !== null) return frozen
    const [from, to] = slide.frames
    return Math.min(to, from + ((frameNow() - enteredAt.current) / 1000) * FPS)
  }, [frozen, slide])
  const stopped = frozenTime()
  const time = useCallback(() => stopped ?? (frameNow() - startedAt.current) / 1000, [stopped])

  // La URL dice en qué diapositiva estás, y editarla a mano también navega.
  useEffect(() => {
    history.replaceState(null, '', `${location.pathname}${location.search}#${slide.id}`)
  }, [slide.id])
  useEffect(() => {
    const onHash = () => go(indexFromHash(slides))
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [go, slides])

  // Teclado y mando de presentaciones (ver `deckKey`). La app de la transición (05) reenvía aquí sus AvPág/RePág.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const action = deckKey(e)
      if (!action) return
      e.preventDefault()
      if (action === 'next') go(index + 1)
      else if (action === 'previous') go(index - 1)
      else if (action === 'first') go(0, true)
      else if (action === 'last') go(slides.length - 1)
      else if (action === 'fullscreen') {
        if (document.fullscreenElement) void document.exitFullscreen()
        else void document.documentElement.requestFullscreen()
      } else if (action === 'free') setFree((v) => !v)
      else if (action === 'stats') setStats((v) => !v)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [go, index, slides.length])

  return (
    <DeckContext value={{ slides, index, entry, slide, go, playhead, time, frozen: frozen !== null || stopped !== null, free, stats }}>
      {children}
    </DeckContext>
  )
}
