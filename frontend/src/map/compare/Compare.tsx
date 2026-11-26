import './compare.css'

import type { Map as MapLibreMap, StyleSpecification } from 'maplibre-gl'
import { type KeyboardEvent, type PointerEvent, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'

import { BACKGROUNDS } from '../backgrounds'
import type { Background } from '../basemap'
import { curtainAfterKey, curtainAtPointer, curtainCut } from './curtain'
import { createSecondMap, type SecondMap } from './secondMap'
import { compareShortcuts, type CompareSides } from './sides'

interface CompareProps {
  /** El mapa principal, ya cargado. Es el lado izquierdo: quien monta Comparar le pone el fondo `sides.left`. */
  map: MapLibreMap
  /** El estilo de MapLibre de cada fondo, para el segundo mapa. Con una función estable (`useCallback`), el estilo solo
   *  se calcula al cambiar el lado. */
  styleFor: (side: Background) => StyleSpecification
  /** Los fondos que tiene el análisis, en el orden de los selectores. */
  available: readonly Background[]
  /** Los dos lados (`defaultSides` al abrir). */
  sides: CompareSides
  /** La persona cambia un lado con su selector o con «True Color | SWIR». */
  onChange: (sides: CompareSides) => void
}

/** Comparar con cortina, como la maqueta del cliente final: el mapa principal a la izquierda y, encima, un
 *  segundo mapa con la misma cámara del que solo se ve lo que queda a la derecha de la cortina. La cortina se arrastra
 *  por su asa con el ratón o con el dedo, o se mueve con las flechas con el asa enfocada; arriba de cada mitad, el
 *  selector de su fondo y, a la izquierda, los dos atajos (`compareShortcuts`). Montado, compara; al desmontarlo, el
 *  segundo mapa se quita entero.
 *
 *  La cortina y los selectores van dentro del contenedor del mapa principal, para medir en px del mapa; los selectores,
 *  dentro del área libre de la interfaz (`--cromo-*`). Lo que cambia fuera del mapa al comparar (las capas del
 *  análisis apagadas, el botón Fondo oculto, el fondo de antes al salir) es de quien lo monta. */
export function Compare({ map, styleFor, available, sides, onChange }: CompareProps) {
  const [fraction, setFraction] = useState(0.5)
  const [width, setWidth] = useState(() => map.getContainer().clientWidth)
  const second = useRef<SecondMap | null>(null)
  /** El puntero que arrastra el asa, mientras la arrastra. */
  const dragPointer = useRef<number | null>(null)
  const style = useMemo(() => styleFor(sides.right), [styleFor, sides.right])
  const cut = curtainCut(fraction, width)

  // El segundo mapa, al abrir, y fuera al cerrar. Antes de pintar: así no se ve un instante entero, sin recortar.
  useLayoutEffect(() => {
    const opened = createSecondMap(map, style)
    second.current = opened
    const resize = () => setWidth(map.getContainer().clientWidth)
    resize()
    map.on('resize', resize)
    return () => {
      map.off('resize', resize)
      opened.remove()
      second.current = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- uno por apertura; el estilo lo cambia el efecto de abajo
  }, [map])
  useLayoutEffect(() => second.current?.setClip(cut.clipPath), [map, cut.clipPath])
  useEffect(() => second.current?.setStyle(style), [map, style])

  const onPointerDown = (e: PointerEvent<HTMLDivElement>) => {
    dragPointer.current = e.pointerId
    e.currentTarget.setPointerCapture(e.pointerId)
  }
  const onPointerMove = (e: PointerEvent<HTMLDivElement>) => {
    if (dragPointer.current === e.pointerId)
      setFraction(curtainAtPointer(e.clientX, map.getContainer().getBoundingClientRect()))
  }
  // Soltar, un gesto cancelado (el sistema, otra ventana) o perder el puntero, como la cortina del visor.
  const onPointerEnd = () => {
    dragPointer.current = null
  }
  // Las flechas son de la cortina mientras su asa tiene el foco: no llegan a los atajos de la página (la línea de tiempo).
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const next = curtainAfterKey(fraction, e.key)
    if (next === null) return
    e.preventDefault()
    e.stopPropagation()
    setFraction(next)
  }

  /** El selector del fondo de un lado: ◀ a la izquierda, ▶ a la derecha. */
  const sideSelect = (side: keyof CompareSides, label: string, name: (id: Background) => string) => (
    <select
      aria-label={label}
      value={sides[side]}
      onChange={(e) => onChange({ ...sides, [side]: e.target.value as Background })}
    >
      {available.map((id) => (
        <option key={id} value={id}>
          {name(id)}
        </option>
      ))}
    </select>
  )
  const leftPercent = Math.round(fraction * 100)
  return createPortal(
    <div className="compare">
      <div className="compare-curtain" style={{ left: cut.x }}>
        <div
          className="compare-handle"
          role="slider"
          tabIndex={0}
          aria-label="Cortina de Comparar"
          aria-valuemin={5}
          aria-valuemax={95}
          aria-valuenow={leftPercent}
          aria-valuetext={
            `${leftPercent} % ${BACKGROUNDS[sides.left].name}, ` + `${100 - leftPercent} % ${BACKGROUNDS[sides.right].name}`
          }
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerEnd}
          onPointerCancel={onPointerEnd}
          onLostPointerCapture={onPointerEnd}
          onKeyDown={onKeyDown}
        >
          ◀▶
        </div>
      </div>
      <div className="compare-side compare-left">
        {sideSelect('left', 'Fondo de la izquierda', (id) => `◀ ${BACKGROUNDS[id].name}`)}
        {compareShortcuts(available).map((shortcut) => (
          <button
            key={shortcut.label}
            type="button"
            className="compare-shortcut"
            aria-pressed={shortcut.sides.left === sides.left && shortcut.sides.right === sides.right}
            title={shortcut.title}
            onClick={() => onChange(shortcut.sides)}
          >
            {shortcut.label}
          </button>
        ))}
      </div>
      <div className="compare-side compare-right">
        {sideSelect('right', 'Fondo de la derecha', (id) => `${BACKGROUNDS[id].name} ▶`)}
      </div>
    </div>,
    map.getContainer(),
  )
}
