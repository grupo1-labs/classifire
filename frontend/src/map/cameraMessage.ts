import { useSyncExternalStore } from 'react'

import type { LonLat } from './mercator'

// El gancho de la transición de la presentación: la presentación lleva la app en un marco del mismo
// origen y, al acabar la transición, le manda la cámara con la que tiene que seguir. La app abre la pestaña Mapa, pone
// esa cámara y avisa cuando el mapa ya está pintado. Se escucha desde que carga la app: el mensaje puede llegar antes
// de que se abra el mapa.

/** El mensaje con la cámara: `{type, center, zoom, pitch, bearing}`, como la de MapLibre. El centro está a 0 m (la
 *  cámara no se pega al relieve). Inclinada, es la vista 3D, con el relieve ×2,5 desde 20°. */
export const CAMERA_MESSAGE = 'wildfire:camera'
/** La respuesta al marco padre cuando el mapa ya ha pintado la cámara pedida. */
export const CAMERA_READY_MESSAGE = 'wildfire:camera-ready'

/** Una cámara de MapLibre. */
export interface MapCamera {
  center: LonLat
  zoom: number
  pitch: number
  bearing: number
}

const isNumber = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value)

/** La cámara de un mensaje, o null si no es uno de cámara bien formado. */
export function readCamera(data: unknown): MapCamera | null {
  if (typeof data !== 'object' || data === null) return null
  const { type, center, zoom, pitch, bearing } = data as Record<string, unknown>
  if (type !== CAMERA_MESSAGE || !Array.isArray(center) || center.length !== 2) return null
  const [lon, lat] = center as unknown[]
  if (!isNumber(lon) || !isNumber(lat) || Math.abs(lat) > 85) return null
  if (!isNumber(zoom) || !isNumber(pitch) || !isNumber(bearing)) return null
  return { center: [lon, lat], zoom, pitch, bearing }
}

/** La última cámara pedida que el mapa aún no ha puesto. */
let requested: MapCamera | null = null
const listeners = new Set<() => void>()
const notify = () => listeners.forEach((listener) => listener())

function onMessage(event: MessageEvent) {
  if (event.source !== window.parent || event.origin !== location.origin) return
  const camera = readCamera(event.data)
  if (!camera) return
  requested = camera
  notify()
}
window.addEventListener('message', onMessage)

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

/** La cámara que ha pedido la presentación y el mapa aún no ha puesto, o null. */
export function useRequestedCamera(): MapCamera | null {
  return useSyncExternalStore(subscribe, () => requested)
}

/** El mapa ya ha pintado `camera`: deja de estar pedida, si no se ha pedido otra entre tanto, y se le dice al marco
 *  padre. */
export function acknowledgeCamera(camera: MapCamera): void {
  if (requested && JSON.stringify(requested) === JSON.stringify(camera)) {
    requested = null
    notify()
  }
  window.parent.postMessage({ type: CAMERA_READY_MESSAGE }, location.origin)
}
