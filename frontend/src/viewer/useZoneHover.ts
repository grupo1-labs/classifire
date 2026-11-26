import type { PickingInfo } from '@deck.gl/core'
import { useCallback, useEffect, useRef, useState } from 'react'

import type { LayerKind } from '@/api/types'

import type { Zone } from './layers'
import { zoneText } from './tooltip'

/** Ms que el puntero tiene que quedarse quieto para que salga el tooltip. Buscar todas las zonas cuesta una pasada
 *  de picking por zona: hacerlo con cada movimiento del ratón llevaba el visor a saltos (con el 24 jul, fotogramas
 *  de hasta 130 ms). */
const HOVER_REST_MS = 120

/** Lo que dice el tooltip de cada zona bajo el puntero, con su capa, y dónde está el puntero, en px de la vista. */
export interface Hover {
  x: number
  y: number
  lines: [text: string, kind: LayerKind][]
}

/** Las líneas del tooltip: las zonas bajo el puntero, de arriba abajo, una vez cada texto. De cada capa, las que tienen
 *  el puntero dentro (deck.gl las toca por su cara); el contorno de una zona solo cuenta si ninguna de su capa lo
 *  tiene dentro, que es lo que pasa con un trozo de fuego más pequeño que un píxel de pantalla. */
function tooltipLines(infos: PickingInfo[]): Hover['lines'] {
  const hits = infos.flatMap(({ object, sourceLayer }) =>
    object ? [{ zone: object as Zone, face: !sourceLayer?.id.endsWith('-stroke') }] : [],
  )
  const inside = new Set(hits.filter((hit) => hit.face).map((hit) => hit.zone.kind))
  const zones = hits.filter((hit) => hit.face || !inside.has(hit.zone.kind)).map((hit) => hit.zone)
  return [...new Map(zones.map((zone) => [zoneText(zone), zone.kind]))]
}

/** El tooltip de las zonas de una vista de deck.gl (el visor o el mapa). Al mover el ratón se esconde, y sale cuando
 *  el puntero se para sobre alguna zona o al tocarla. `pick` da todas las zonas bajo un punto, de arriba abajo (el
 *  `pickMultipleObjects` de deck.gl): también lo que hay debajo del humo. Los manejadores no cambian entre renders. */
export function useZoneHover(pick: (x: number, y: number) => PickingInfo[]) {
  const [hover, setHover] = useState<Hover | null>(null)
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined)
  const latestPick = useRef(pick)
  useEffect(() => {
    latestPick.current = pick
  })
  useEffect(() => () => clearTimeout(timer.current), [])

  const show = useCallback((x: number, y: number) => {
    const lines = tooltipLines(latestPick.current(x, y))
    setHover(lines.length ? { x, y, lines } : null)
  }, [])
  /** Lo esconde, p. ej. cuando la vista se mueve debajo del puntero. */
  const hide = useCallback(() => {
    clearTimeout(timer.current)
    setHover(null)
  }, [])
  const onHover = useCallback(
    ({ x, y, picked }: PickingInfo) => {
      hide()
      if (picked) timer.current = setTimeout(() => show(x, y), HOVER_REST_MS)
    },
    [hide, show],
  )
  const onClick = useCallback(({ x, y, picked }: PickingInfo) => picked && show(x, y), [show])

  return { hover, onHover, onClick, hide }
}
