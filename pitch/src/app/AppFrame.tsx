import { useEffect, useRef, useState } from 'react'
import { DEFAULT_BLEND, useDeck } from '../deck/deck'
import { deckKey } from '../deck/keys'
import type { AppView } from '../scene/appView'
import { measureMap, readMapCamera, useAppCamera } from './appCamera'
import { OFFICIAL_PAIR_SLUG, appLink } from './appLink'

/** La app con el par oficial principal abierto (`OFFICIAL_PAIR_SLUG`), por el proxy de vite.config.ts (mismo origen). */
const APP_SRC = `/app/?resultado=${OFFICIAL_PAIR_SLUG}`

/** En 3D, lo que se espera como mucho a que la app conteste que ha pintado su cámara, una vez que ha llegado la de la
 *  escena: si no contesta, se funde igual. Al cargar ya tiene la cámara, así que suele contestar mientras vuela. */
const READY_WAIT_MS = 4000
const READY_POLL_MS = 100

/** La diapositiva en que la app se funde encima de la escena. */
const TRANSITION = 'transicion'

/** Lo que tarda la app en fundirse encima, en segundos, una vez que la cámara ha llegado, y en recogerse. */
const FADE = 1

/** Cada cuánto se mira si la app está arrancada y dónde pinta su visor. */
const CHECK_MS = 3000
const MEASURE_MS = 1000

/** Las teclas de la app que son de la presentación: las del mando (AvPág/RePág, y F5, que no recarga). */
const REMOTE_KEYS = new Set(['PageDown', 'PageUp', 'F5'])

/**
 * La caja del visor de la app, sin su borde: donde deck.gl pinta la imagen (`.viewer`, en
 * frontend/src/viewer/Viewer.tsx). Sin el visor delante (sin análisis, o en la pestaña Mapa) da null.
 */
function measure(frame: HTMLIFrameElement): AppView | null {
  const box = frame.contentDocument?.querySelector('.viewer')
  if (!box) return null
  const rect = box.getBoundingClientRect()
  const style = getComputedStyle(box)
  const [left, right, top, bottom] = ['Left', 'Right', 'Top', 'Bottom'].map((side) =>
    parseFloat(style.getPropertyValue(`border-${side.toLowerCase()}-width`)),
  ) as [number, number, number, number]
  return {
    viewport: { width: window.innerWidth, height: window.innerHeight },
    viewer: { left: rect.left + left, top: rect.top + top, width: rect.width - left - right, height: rect.height - top - bottom },
  }
}

/** Si la app está arrancada: lo pregunta a `/__app-health` (vite.config.ts), que no deja errores en la consola. */
function useAppUp(enabled: boolean): boolean {
  const [up, setUp] = useState(false)
  useEffect(() => {
    if (!enabled) return
    let alive = true
    const check = () =>
      fetch('/__app-health')
        .then((r) => r.json() as Promise<{ up: boolean }>)
        .then((body) => body.up === true)
        .catch(() => false)
        .then((next) => alive && setUp(next))
    void check()
    const id = setInterval(check, CHECK_MS)
    return () => {
      alive = false
      clearInterval(id)
    }
  }, [enabled])
  return up
}

/**
 * La app real detrás de la presentación. Se carga oculta desde el principio, en Grafito y con el par
 * oficial principal abierto por enlace, y se mide dónde pinta (`appLink`, que usa el encuadre de la transición).
 * En la transición, cuando la cámara ha llegado, se funde encima y queda delante: entonces la escena 3D deja de
 * pintarse (`onFront`) y AvPág/RePág del mando, dentro de la app, siguen pasando diapositivas. Al salir se
 * recoge. Sin la app arrancada lo avisa en la transición, que se queda en el análisis. Con `?f=` (capturas y
 * PDF) no se carga: la transición sale siempre igual.
 *
 * En 3D (la de la final), al cargar le manda la cámara de la vista 3D (`mapCamera`), que abre su pestaña
 * Mapa: así el mapa ya está listo en la transición. Se mide su mapa, y se le vuelve a mandar la cámara si su alto pide
 * otro zoom y al entrar en la transición, por si en un ensayo se movió. La app se funde cuando ha llegado la cámara de
 * la escena y la app contesta que ya ha pintado la suya.
 *
 * Con `?transicion=2d`, la escena vuela sobre su visor, si lo tiene delante. El par oficial tiene georreferencia y la
 * app lo abre en su pestaña Mapa: sin visor, la app se funde sin más sobre el análisis.
 */
export function AppFrame({ onFront }: { onFront: (front: boolean) => void }) {
  const deck = useDeck()
  const { slide, entry, frozen } = deck
  const up = useAppUp(!frozen)
  const frame = useRef<HTMLIFrameElement>(null)
  const [measured, setMeasured] = useState(false)
  const [phase, setPhase] = useState<'hidden' | 'fading' | 'front'>('hidden')
  const appCamera = useAppCamera(frame, appLink.end === '3d')
  const latest = useRef(deck)
  useEffect(() => {
    latest.current = deck
  })
  const ready = up && measured && !frozen

  // dónde pinta el visor (o, en 3D, el mapa): cambia con la ventana y cuando la app termina de abrir el análisis.
  // En 2D, sin visor delante, basta con que la app haya abierto el análisis (su visor o su mapa): se funde sin más
  useEffect(() => {
    if (!up) return
    const update = () => {
      const iframe = frame.current
      if (appLink.end === '3d') {
        const map = iframe ? measureMap(iframe) : null
        const camera = map && appCamera.fit(map)
        appLink.map = map && camera ? { viewport: { width: window.innerWidth, height: window.innerHeight }, map, camera } : null
        setMeasured(appLink.map !== null)
      } else {
        appLink.view = iframe ? measure(iframe) : null
        setMeasured(appLink.view !== null || (iframe !== null && measureMap(iframe) !== null))
      }
    }
    const id = setInterval(update, MEASURE_MS)
    window.addEventListener('resize', update)
    return () => {
      clearInterval(id)
      window.removeEventListener('resize', update)
      appLink.view = null
      appLink.map = null
      setMeasured(false)
    }
  }, [up, appCamera])

  // en 3D, al entrar en la transición se vuelve a mandar la cámara
  useEffect(() => {
    if (slide.id === TRANSITION) appCamera.resend()
  }, [slide, entry, appCamera])

  // en la transición, la app entra cuando la cámara ha llegado (en 3D, y cuando la app ha pintado la suya, o pasado
  // READY_WAIT_MS); en cualquier otra diapositiva se recoge
  useEffect(() => {
    if (slide.id !== TRANSITION || !ready) {
      setPhase('hidden')
      return
    }
    const arrival = (slide.blend ?? DEFAULT_BLEND) * 1000
    const start = performance.now()
    let timer = 0
    const fade = () => {
      if (!appCamera.painted() && performance.now() - start < arrival + READY_WAIT_MS) {
        timer = window.setTimeout(fade, READY_POLL_MS)
        return
      }
      setPhase('fading')
      timer = window.setTimeout(() => setPhase('front'), FADE * 1000)
    }
    timer = window.setTimeout(fade, arrival)
    return () => clearTimeout(timer)
  }, [slide, entry, ready, appCamera])

  // con la app delante, cualquier tecla que pase de diapositiva pone antes la escena en la cámara de la app (en 3D), sin
  // pintarla: al recogerse la app, el vuelo sale de lo que se veía. Va en la captura, antes que quien pasa de diapositiva
  // (DeckProvider en la presentación; `onLoad` dentro de la app)
  useEffect(() => {
    const app = frame.current?.contentWindow
    if (phase !== 'front' || appLink.end !== '3d' || !app) return
    const follow = (e: KeyboardEvent) => {
      const camera = deckKey(e) && frame.current ? readMapCamera(frame.current) : null
      if (camera) appLink.follow?.(camera)
    }
    for (const target of [window, app]) target.addEventListener('keydown', follow, true)
    return () => {
      for (const target of [window, app]) target.removeEventListener('keydown', follow, true)
    }
  }, [phase])

  // con la app delante, la escena no se pinta y el teclado va a la app; al recogerla, vuelve la presentación
  useEffect(() => {
    onFront(phase === 'front')
    const iframe = frame.current
    if (phase === 'front') iframe?.contentWindow?.focus()
    else if (iframe && document.activeElement === iframe) {
      iframe.blur()
      window.focus()
    }
  }, [phase, onFront])

  // el mando dentro de la app: AvPág y RePág pasan diapositivas, y F5 no recarga la app. En 3D, la primera cámara
  function onLoad() {
    appCamera.start()
    frame.current?.contentWindow?.addEventListener('keydown', (e) => {
      if (!REMOTE_KEYS.has(e.key)) return
      const action = deckKey(e)
      if (!action) return
      e.preventDefault()
      const { go, index } = latest.current
      if (action === 'next') go(index + 1)
      else if (action === 'previous') go(index - 1)
    })
  }

  return (
    <>
      {up && !frozen && (
        <iframe
          ref={frame}
          src={APP_SRC}
          title="ClassiFire"
          onLoad={onLoad}
          inert={phase !== 'front'}
          tabIndex={-1}
          className="fixed inset-0 h-full w-full border-0 transition-opacity ease-in-out"
          style={{
            opacity: phase === 'hidden' ? 0 : 1,
            transitionDuration: `${FADE}s`,
            pointerEvents: phase === 'front' ? 'auto' : 'none',
          }}
        />
      )}
      {slide.id === TRANSITION && !ready && !frozen && (
        <p className="slide-in fixed bottom-8 left-1/2 -translate-x-1/2 rounded bg-black/70 px-4 py-2 text-base">
          {up
            ? 'La app no ha abierto Ávila-Madrid: la demo va en su pestaña (Ctrl+Tab).'
            : 'La app no está arrancada (make demo): la demo va en su pestaña (Ctrl+Tab).'}
        </p>
      )}
    </>
  )
}

