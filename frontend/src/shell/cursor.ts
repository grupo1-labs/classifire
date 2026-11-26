import { useSyncExternalStore } from 'react'

import type { WindGrid, WindLevel } from '@/map/wind/wind'

/** Dónde está el cursor sobre el mapa, en grados. */
export interface LngLat {
  lng: number
  lat: number
}

// Fuera de React: el mapa lo cambia con cada movimiento del ratón, y así solo se vuelve a pintar la barra de estado.
let cursor: LngLat | null = null
const listeners = new Set<() => void>()

/** Lo llama el mapa: la posición bajo el cursor, o null al salir de él. */
export function setCursor(next: LngLat | null) {
  cursor = next
  for (const listener of listeners) listener()
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

/** La posición del cursor sobre el mapa, o null si no está encima. */
export function useCursor(): LngLat | null {
  return useSyncExternalStore(subscribe, () => cursor)
}

/** El viento que el pie lee bajo el cursor: la malla de la hora del paso y los niveles con su capa encendida.
 *  Lo publica el mapa; antes iba en la leyenda, que cambiaba de ancho al mover el ratón. */
export interface CursorWindSource {
  grid: WindGrid
  levels: WindLevel[]
}

let windSource: CursorWindSource | null = null
const windListeners = new Set<() => void>()

/** Lo llama el mapa, al cambiar la malla del viento o sus capas; null sin viento. */
export function setCursorWindSource(next: CursorWindSource | null) {
  windSource = next
  for (const listener of windListeners) listener()
}

function subscribeWind(listener: () => void) {
  windListeners.add(listener)
  return () => windListeners.delete(listener)
}

/** El viento que se lee bajo el cursor, o null si no hay. */
export function useCursorWindSource(): CursorWindSource | null {
  return useSyncExternalStore(subscribeWind, () => windSource)
}
