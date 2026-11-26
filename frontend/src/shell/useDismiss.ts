import { type RefObject, useEffect, useRef } from 'react'

/** Cierra un panel al pulsar fuera de él: con `open`, un toque o un clic que empieza fuera de todos los
 *  `inside` (el panel y lo que lo abre) llama a `onDismiss`. Mira dónde cae el puntero, así que nada de dentro tiene que
 *  parar sus clics. */
export function useDismiss(open: boolean, inside: RefObject<HTMLElement | null>[], onDismiss: () => void): void {
  const latest = useRef({ inside, onDismiss })
  latest.current = { inside, onDismiss }
  useEffect(() => {
    if (!open) return
    const down = (event: PointerEvent) => {
      const target = event.target as Node | null
      if (latest.current.inside.some((ref) => target && ref.current?.contains(target))) return
      latest.current.onDismiss()
    }
    document.addEventListener('pointerdown', down)
    return () => document.removeEventListener('pointerdown', down)
  }, [open])
}
