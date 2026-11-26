import { useThree } from '@react-three/fiber'
import { useEffect, useMemo, useRef, type RefObject } from 'react'
import { Matrix4, type Camera } from 'three'
import { toVector } from '../deck/framing'
import { mapCamera, mapFraming, type Box, type MapCamera } from '../scene/appView'
import { appLink } from './appLink'

// La cámara de la vista 3D en la app de detrás (la transición por defecto): se le manda por su gancho
// (frontend/src/map/cameraMessage.ts), que abre su pestaña Mapa y pone la cámara, y contesta cuando su mapa ya la
// ha pintado. Si cambian esos mensajes o el lienzo de MapLibre, la transición 3D deja de cuadrar (ver «Trampas»).

const CAMERA_MESSAGE = 'wildfire:camera'
const CAMERA_READY_MESSAGE = 'wildfire:camera-ready'

/** El alto del mapa de la app, en fracción de la ventana, hasta que se mide (792 de 1080 a 1920 × 1080): con él va la
 *  primera cámara, la que abre el mapa, y al medirlo se manda la buena. */
const MAP_HEIGHT_GUESS = 0.73

/**
 * La caja del mapa de la app en la vista 3D: su lienzo de MapLibre, que mide lo mismo que su cámara
 * (frontend/src/map/MapView.tsx). Sin el mapa abierto, null.
 */
export function measureMap(frame: HTMLIFrameElement): Box | null {
  const canvas = frame.contentDocument?.querySelector('.maplibregl-canvas')
  if (!canvas) return null
  const { left, top, width, height } = canvas.getBoundingClientRect()
  return width > 0 && height > 0 ? { left, top, width, height } : null
}

/** Lo que se lee del mapa de MapLibre de la app: su cámara. */
interface MapLike {
  getCenter: () => { lng: number; lat: number }
  getZoom: () => number
  getPitch: () => number
  getBearing: () => number
}

const isMap = (value: unknown): value is MapLike =>
  typeof value === 'object' &&
  value !== null &&
  ['getCenter', 'getZoom', 'getPitch', 'getBearing'].every((name) => typeof (value as Record<string, unknown>)[name] === 'function')

/** Hasta cuántos componentes por encima del contenedor del mapa se busca el que lo guarda. */
const FIBER_DEPTH = 12

/**
 * La cámara que tiene ahora el mapa de la app, con el contenedor de MapLibre (`.maplibregl-map`), o null si no se
 * encuentra. La app no la publica (su gancho solo la recibe; frontend/src/map/cameraMessage.ts), así que se lee del
 * componente que guarda el mapa: React deja su fibra en el elemento (`__reactFiber$…`) y, subiendo por ella, el
 * primer `useRef` cuyo valor tiene la cámara de MapLibre es el mapa (`map` de MapView.tsx). Así la vuelta de la app a
 * «¿Por qué fiarse?» arranca desde donde el ponente la dejó. Si React o la app cambian y no se encuentra,
 * da null y la vuelta sale desde la cámara de la transición, como antes.
 */
export function mapCameraOf(container: object): MapCamera | null {
  try {
    const key = Object.keys(container).find((name) => name.startsWith('__reactFiber$'))
    type Hook = { memoizedState?: { current?: unknown } | null; next?: Hook | null }
    type Fiber = { memoizedState?: Hook | null; return?: Fiber | null }
    let fiber = key ? ((container as Record<string, unknown>)[key] as Fiber | null) : null
    for (let depth = 0; fiber && depth < FIBER_DEPTH; depth++, fiber = fiber.return ?? null) {
      for (let hook = fiber.memoizedState; hook && typeof hook === 'object' && 'next' in hook; hook = hook.next ?? null) {
        const map = hook.memoizedState?.current
        if (!isMap(map)) continue
        const { lng, lat } = map.getCenter()
        return { center: [lng, lat], zoom: map.getZoom(), pitch: map.getPitch(), bearing: map.getBearing() }
      }
    }
  } catch {
    // una fibra con otra forma: no hay cámara que leer
  }
  return null
}

/** La cámara que tiene ahora la app de `frame` en su pestaña Mapa (ver `mapCameraOf`), o null. */
export function readMapCamera(frame: HTMLIFrameElement): MapCamera | null {
  const container = frame.contentDocument?.querySelector('.maplibregl-map')
  return container ? mapCameraOf(container) : null
}

/** La cámara de la vista 3D en la app de detrás. */
export interface AppCamera {
  /** Manda la primera cámara, que abre el mapa: al cargar la app, para que su relieve esté listo en la transición. */
  start: () => void
  /** Con la caja medida del mapa: si su alto pide otro zoom, manda la buena. Da la cámara que se le ha mandado. */
  fit: (map: Box) => MapCamera | null
  /** La vuelve a mandar, al entrar en la transición: la app vuelve al mapa aunque en un ensayo se moviera. */
  resend: () => void
  /** Si la app ya ha contestado que ha pintado la última cámara. */
  painted: () => boolean
}

/**
 * La cámara de la vista 3D en la app de `frame`. Sin `enabled` (la transición acaba en el visor), no manda nada y
 * siempre está pintada. La respuesta no dice de qué cámara es: si llega la de una anterior justo después de mandar
 * otra, se da por pintada la nueva unos milisegundos antes de tiempo.
 */
export function useAppCamera(frame: RefObject<HTMLIFrameElement | null>, enabled: boolean): AppCamera {
  const posted = useRef<MapCamera | null>(null)
  const painted = useRef(!enabled)

  useEffect(() => {
    if (!enabled) return
    const onMessage = (e: MessageEvent) => {
      const fromApp = e.source === frame.current?.contentWindow && e.origin === location.origin
      if (fromApp && (e.data as { type?: unknown } | null)?.type === CAMERA_READY_MESSAGE) painted.current = true
    }
    window.addEventListener('message', onMessage)
    return () => window.removeEventListener('message', onMessage)
  }, [enabled, frame])

  return useMemo(() => {
    const send = (camera: MapCamera) => {
      posted.current = camera
      painted.current = false
      frame.current?.contentWindow?.postMessage({ type: CAMERA_MESSAGE, ...camera, center: [...camera.center] }, location.origin)
    }
    return {
      start: () => {
        if (enabled) send(mapCamera(window.innerHeight * MAP_HEIGHT_GUESS))
      },
      fit: (map) => {
        if (!enabled || !posted.current) return null
        const camera = mapCamera(map.height)
        if (Math.abs(camera.zoom - posted.current.zoom) > 1e-6) send(camera)
        return posted.current
      },
      resend: () => {
        if (enabled && posted.current) send(posted.current)
      },
      painted: () => painted.current,
    }
  }, [enabled, frame])
}

/**
 * Dentro del lienzo: le da a `appLink.follow` la cámara de la escena, que se pone con la pose de MapLibre de la cámara
 * que tiene la app (`mapFraming`), sin pintar. `CameraRig` sale de esa pose al cambiar de diapositiva. La focal y el
 * centro de la perspectiva son los de la transición, que no cambian con la cámara de la app.
 */
export function FollowApp() {
  const camera = useThree((s) => s.camera) as Camera
  useEffect(() => {
    appLink.follow = (live) => {
      if (!appLink.map) return
      const { position, target, up } = mapFraming({ ...appLink.map, camera: live })
      const eye = toVector(position)
      camera.position.copy(eye)
      camera.quaternion.setFromRotationMatrix(new Matrix4().lookAt(eye, toVector(target), toVector(up ?? [0, 0, 1])))
    }
    return () => {
      appLink.follow = null
    }
  }, [camera])
  return null
}
