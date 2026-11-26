import { describe, expect, it } from 'vitest'
import { mapCameraOf } from './appCamera'

// Cómo encuentra la presentación la cámara que tiene la app en su mapa, para que la vuelta arranque desde ella.

/** Un mapa de MapLibre de mentira, con la cámara que se lee. */
const map = {
  getCenter: () => ({ lng: -4.4, lat: 40.3 }),
  getZoom: () => 9.5,
  getPitch: () => 50,
  getBearing: () => -20,
}

/** Un contenedor como el de React: su fibra, y encima la de MapView con sus hooks (un estado, el ref del contenedor y el del mapa). */
function container(hooks: unknown[]) {
  let list: unknown = null
  for (const state of [...hooks].reverse()) list = { memoizedState: state, next: list }
  const mapView = { memoizedState: list, return: null }
  const div = { memoizedState: null, return: { memoizedState: null, return: mapView } }
  return { className: 'maplibregl-map', '__reactFiber$x1y2': div }
}

describe('mapCameraOf', () => {
  it('lee la cámara del mapa que guarda el componente de encima', () => {
    expect(mapCameraOf(container([false, { current: {} }, { current: map }]))).toEqual({
      center: [-4.4, 40.3],
      zoom: 9.5,
      pitch: 50,
      bearing: -20,
    })
  })

  it('sin la fibra de React o sin el mapa, null: la vuelta sale desde la cámara de la transición', () => {
    expect(mapCameraOf({ className: 'maplibregl-map' })).toBeNull()
    expect(mapCameraOf(container([false, { current: null }]))).toBeNull()
    const broken = { '__reactFiber$x': { get memoizedState() { throw new Error('otra forma') } } }
    expect(mapCameraOf(broken)).toBeNull()
  })
})
