import { useCallback } from 'react'
import type { Framing } from '../deck/framing'
import { useSceneValue } from '../deck/sceneValue'
import { appFraming, mapFraming, type AppMap, type AppView, type MapCamera } from '../scene/appView'

/**
 * Dónde acaba la transición a la app: en la vista 3D de su pestaña Mapa, la de la final (se eligió el
 * 15 oct), o con `?transicion=2d`, en su visor 2D.
 */
export type TransitionEnd = '2d' | '3d'

/** Dónde acaba la transición según la URL de la presentación: en la vista 3D, salvo con `?transicion=2d`. */
export function transitionEnd(search: string): TransitionEnd {
  return new URLSearchParams(search).get('transicion') === '2d' ? '2d' : '3d'
}

/**
 * El resultado precalculado que abre la app de detrás (`?resultado=`): el del par oficial principal, Ávila-Madrid
 * (el primero de data/reto/par-oficial.json), el de la demo. Tiene georreferencia, así que la app lo abre en su
 * pestaña Mapa.
 */
export const OFFICIAL_PAIR_SLUG = 'avila-madrid-2026-07-26'

/**
 * Lo que la presentación sabe de la app que lleva detrás, fuera de React para leerlo en cada
 * fotograma: dónde acaba la transición (`end`, de la URL al cargar; sin URL, en las pruebas, la de por defecto) y,
 * cuando la app está arrancada, cargada y medida (lo pone `AppFrame`), dónde pinta su visor (`view`, en 2D) o su mapa
 * y con qué cámara (`map`, en 3D).
 */
export const appLink: {
  end: TransitionEnd
  view: AppView | null
  map: AppMap | null
  /**
   * Pone la cámara de la escena donde está la de la app, sin pintar (la escena no se pinta con la app delante): así, al
   * recogerse la app, el vuelo a la siguiente diapositiva arranca desde lo que se veía. Lo pone `FollowApp`,
   * dentro del lienzo; lo llama `AppFrame` con la cámara que lee de la app.
   */
  follow: ((camera: MapCamera) => void) | null
} = {
  end: transitionEnd(typeof location === 'undefined' ? '' : location.search),
  view: null,
  map: null,
  follow: null,
}

/** Si la app está medida para la transición que toca. */
const linked = () => (appLink.end === '3d' ? appLink.map : appLink.view) !== null

/**
 * El encuadre en que acaba la transición: justo sobre el visor de la app o, en 3D, con la cámara de su mapa. Sin la app
 * medida, `fallback`: la transición no se hace.
 */
export function transitionFraming(fallback: Framing): Framing {
  if (appLink.end === '3d') return appLink.map ? mapFraming(appLink.map) : fallback
  return appLink.view ? appFraming(appLink.view) : fallback
}

/**
 * El valor de escena `app` (la escena encaja con la app), para leerlo en cada fotograma. Sin la app, 0: la
 * transición no se hace y la escena se queda como en el análisis.
 */
export function useAppValue(): () => number {
  const value = useSceneValue('app')
  return useCallback(() => (linked() ? value() : 0), [value])
}
