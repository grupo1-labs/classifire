import { type RefObject, useId } from 'react'

import { BACKGROUNDS } from './backgrounds'
import type { Background, BackgroundOption } from './basemap'
import { useDropdown } from './mapControls'

interface BasemapPickerProps {
  options: BackgroundOption[]
  chosen: Background
  onChoose: (background: Background) => void
  /** Abierto o no, si lo lleva otro (el mapa, con la tecla F y el carril del móvil). Sin él, lo lleva él solo. */
  open?: boolean
  onOpenChange?: (open: boolean) => void
  /** Lo que no cierra al pulsarlo, aunque esté fuera: el botón del carril del móvil. */
  trigger?: RefObject<HTMLElement | null>
}

/** «Fondo», abajo a la derecha del mapa: la miniatura del fondo puesto, que abre las de todos (maqueta v23). Se cierra
 *  al elegir uno, al pulsar fuera o con Escape. */
export function BasemapPicker({ options, chosen, onChoose, open: controlled, onOpenChange, trigger }: BasemapPickerProps) {
  const { open, setOpen, root, button } = useDropdown(
    controlled === undefined ? undefined : { open: controlled, onOpenChange: (next) => onOpenChange?.(next), trigger },
  )
  const id = useId()

  const thumbnail = options.find((o) => o.id === chosen)?.thumbnail
  return (
    <div ref={root}>
      {open && (
        <div id={id} role="listbox" aria-label="Fondo" className="map-basemaps chamfer">
          {options.map((option) => (
            <button
              key={option.id}
              type="button"
              role="option"
              aria-selected={option.id === chosen}
              className="map-mini"
              onClick={() => {
                onChoose(option.id)
                setOpen(false)
              }}
            >
              {option.thumbnail ? <img src={option.thumbnail} alt="" /> : <span className="map-mini-empty" />}
              <b>{BACKGROUNDS[option.id].name}</b>
              <small>{BACKGROUNDS[option.id].note}</small>
            </button>
          ))}
        </div>
      )}
      <button
        ref={button}
        type="button"
        className="map-basemap-button"
        title="Cambiar el fondo (F)"
        aria-label={`Fondo: ${BACKGROUNDS[chosen].name}. Cambiar el fondo`}
        aria-expanded={open}
        aria-controls={id}
        style={{ backgroundImage: thumbnail ? `url("${thumbnail}")` : undefined }}
        onClick={() => setOpen(!open)}
      >
        <span>{BACKGROUNDS[chosen].name}</span>
      </button>
    </div>
  )
}
