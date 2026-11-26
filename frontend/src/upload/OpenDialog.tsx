import './open.css'

import { type RefObject, useLayoutEffect, useState } from 'react'

import { IS_STATIC } from '@/data/mode'
import { Gallery, type GalleryEntry } from '@/gallery'

import { UploadForm } from './UploadForm'

interface OpenDialogProps {
  open: boolean
  onClose: () => void
  gallery: GalleryEntry[]
  selectedUrl: string | null
  onOpen: (url: string) => void
  /** Los archivos soltados en cualquier sitio de la app. */
  dropped?: { files: File[]; seq: number }
  /** Lo que lo abre: el título de la barra, bajo el que se pone. */
  anchor: RefObject<HTMLElement | null>
  /** El desplegable: lo de dentro no cuenta como pulsar fuera. */
  dialogRef: RefObject<HTMLDivElement | null>
  isStatic?: boolean
}

/** «Abrir un resultado o analizar un par», el desplegable del título de la barra (tecla O), como el selector
 *  de proyecto de cualquier aplicación: a la izquierda, los resultados precalculados (el plan B); a la derecha, el par
 *  que se analiza en este equipo. En la web pública (ADR 0005), solo los precalculados. Cerrado sigue montado: no se
 *  pierden los archivos elegidos ni el análisis en curso. */
export function OpenDialog({
  open,
  onClose,
  gallery,
  selectedUrl,
  onOpen,
  dropped,
  anchor,
  dialogRef,
  isStatic = IS_STATIC,
}: OpenDialogProps) {
  const [place, setPlace] = useState({ top: 64, left: 12 })
  // Al abrirse, bajo el título y con el foco dentro, para seguir con el teclado.
  useLayoutEffect(() => {
    if (!open) return
    const box = anchor.current?.getBoundingClientRect()
    if (box) setPlace({ top: Math.round(box.bottom + 6), left: Math.round(Math.max(12, Math.min(box.left, innerWidth - 812))) })
    dialogRef.current?.focus()
  }, [open, anchor, dialogRef])

  return (
    <div
      ref={dialogRef}
      className="open-dialog glass hud"
      role="dialog"
      aria-label="Abrir un resultado o analizar un par"
      tabIndex={-1}
      hidden={!open}
      style={place}
    >
      <div className="open-head">
        <span className="caps">Abrir un resultado o analizar un par</span>
        <button type="button" className="icon-btn" aria-label="Cerrar" title="Cerrar (Esc)" onClick={onClose}>
          ✕
        </button>
      </div>
      <div className="open-cols">
        <section className="open-col">
          <h3 className="caps">Análisis disponibles</h3>
          <Gallery entries={gallery} selectedUrl={selectedUrl} onOpen={onOpen} active={open} />
        </section>
        <section className="open-col">
          <h3 className="caps">Analizar un par</h3>
          {isStatic ? (
            <p className="static-note">
              En la versión web se abren los análisis ya hechos. Un par nuevo se analiza en la app instalada en el
              equipo, sin conexión.
            </p>
          ) : (
            <UploadForm onOpen={onOpen} gallery={gallery} dropped={dropped} />
          )}
        </section>
      </div>
      <p className="open-foot">
        <i aria-hidden />
        {isStatic
          ? 'Versión web'
          : 'Procesado en este equipo · sin conexión · ningún dato sale del portátil'}
      </p>
    </div>
  )
}
