/** Lo que la interfaz tapa del mapa, el contrato con el mapa: el padding de su cámara, para que lo
 *  enfocado quede en medio del área libre y sea el centro de giro, y dónde van sus controles. Va en variables de CSS de
 *  `:root`, en px desde el borde del mapa (la ventana entera), y al cambiar se avisa con
 *  el evento `cromo` en `window`:
 *
 *  - `--cromo-arriba`, `--cromo-derecha`, `--cromo-abajo` y `--cromo-izquierda`: el área libre;
 *  - `--leyenda-derecha` y `--leyenda-abajo`: la leyenda, en el bloque de abajo; con la línea de tiempo, encima
 *    de ella;
 *  - `--bloque-abajo`: donde empieza el bloque de abajo, encima del pie (en el móvil, de la hoja): ahí van la línea de
 *    tiempo y, a su derecha, el Fondo del mapa; sin línea de tiempo, es `--leyenda-abajo`;
 *  - `--tiempo-alto`: lo que ocupa la línea de tiempo, con su margen (0 sin ella);
 *  - `--bajo-fichas`: donde acaban las fichas de estado, que pueden ocupar dos filas: debajo van Capas y la ficha;
 *  - `--barra-abajo`: donde acaba la barra de arriba: debajo va el carril. */
import { type RefObject, useCallback, useEffect, useLayoutEffect } from 'react'

export interface Chrome {
  top: number
  right: number
  bottom: number
  left: number
  legendRight: number
  legendBottom: number
  belowChips: number
  barBottom: number
  blockBottom: number
  timeline: number
}

/** Lo que se mide de la pantalla, en px desde arriba del mapa: dónde acaban las fichas y la barra de arriba (en el
 *  móvil, la cabecera entera); la altura de la hoja de abajo y de la ficha, en el móvil; y la de la línea de tiempo (0 o
 *  sin dar, si no la hay). */
export interface ChromeMeasures {
  mobile: boolean
  chipsBottom: number
  headerBottom: number
  sheet: number
  inspector: number
  timeline?: number
}

/** El margen entre los paneles y el mapa, en px. */
const GAP = 10
/** El carril de la izquierda (10 + 42 + 4). */
const RAIL = 56
/** La columna de la derecha (368 px), con su margen a cada lado. */
const COLUMN = 368 + 2 * GAP
/** El pie (26 px) y su margen. */
const FOOTER = 26 + GAP
/** Lo que ocupa abajo la leyenda, encima del pie. */
const LEGEND = 40
/** Los controles del mapa a la derecha del bloque de abajo: el Fondo, de 96 px, y su margen. */
const MAP_CONTROLS = 96 + GAP
/** En el móvil, el carril va a la derecha. */
const MOBILE_RAIL = 56
/** El margen entre la línea de tiempo y lo de encima (la leyenda; en el móvil, la ficha), en px. */
const TIMELINE_GAP = 8

export function chromeFor({ mobile, chipsBottom, headerBottom, sheet, inspector, timeline = 0 }: ChromeMeasures): Chrome {
  const time = timeline ? timeline + TIMELINE_GAP : 0
  if (mobile)
    return {
      top: headerBottom,
      right: MOBILE_RAIL,
      bottom: sheet + time + (inspector ? inspector + 8 : 0),
      left: 0,
      legendRight: MOBILE_RAIL + 6,
      legendBottom: sheet + 8,
      belowChips: headerBottom + 8,
      barBottom: headerBottom,
      blockBottom: sheet + 8,
      timeline: time,
    }
  const belowChips = Math.round(Math.max(chipsBottom, 82) + GAP)
  return {
    top: belowChips,
    right: COLUMN,
    bottom: FOOTER + LEGEND + time,
    left: RAIL,
    legendRight: COLUMN + MAP_CONTROLS,
    legendBottom: FOOTER + time,
    belowChips,
    barBottom: headerBottom,
    blockBottom: FOOTER,
    timeline: time,
  }
}

const VARIABLES: Record<keyof Chrome, string> = {
  top: '--cromo-arriba',
  right: '--cromo-derecha',
  bottom: '--cromo-abajo',
  left: '--cromo-izquierda',
  legendRight: '--leyenda-derecha',
  legendBottom: '--leyenda-abajo',
  belowChips: '--bajo-fichas',
  barBottom: '--barra-abajo',
  blockBottom: '--bloque-abajo',
  timeline: '--tiempo-alto',
}

/** Mide lo que tapa la interfaz dentro de `scene` (el hueco del mapa) con cada pintado de la pantalla y cuando cambian
 *  de tamaño la ventana, la barra o las fichas (que pueden pasar a dos filas), y lo pone en `:root`. En el móvil
 *  cuentan además la hoja de abajo (`sheet`, en px; 0 sin columna) y la ficha. */
export function useChrome(scene: RefObject<HTMLElement | null>, mobile: boolean, sheet: number): void {
  const measure = useCallback(() => {
    const root = scene.current
    if (!root) return
    const top = root.getBoundingClientRect().top
    const below = (selector: string) => {
      const element = root.querySelector(selector)
      return element ? element.getBoundingClientRect().bottom - top : 0
    }
    const inspector = root.querySelector<HTMLElement>('.inspector')
    applyChrome(
      chromeFor({
        mobile,
        chipsBottom: below('.chips'),
        headerBottom: below('.topbar'),
        sheet,
        inspector: mobile && inspector ? inspector.offsetHeight : 0,
        timeline: root.querySelector<HTMLElement>('.timeline')?.offsetHeight ?? 0,
      }),
    )
  }, [scene, mobile, sheet])
  useLayoutEffect(() => measure())
  useEffect(() => {
    const root = scene.current
    if (!root || typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(() => measure())
    observer.observe(root)
    const bar = root.querySelector('.topbar')
    if (bar) observer.observe(bar)
    return () => observer.disconnect()
  }, [scene, measure])
}

let applied: Chrome | null = null

/** Pone las variables en `:root` y, si alguna ha cambiado, avisa con el evento `cromo`. */
export function applyChrome(chrome: Chrome, root: HTMLElement = document.documentElement): void {
  const keys = Object.keys(VARIABLES) as (keyof Chrome)[]
  if (applied && keys.every((k) => applied![k] === chrome[k])) return
  for (const key of keys) root.style.setProperty(VARIABLES[key], `${Math.round(chrome[key])}px`)
  applied = { ...chrome }
  window.dispatchEvent(new Event('cromo'))
}
