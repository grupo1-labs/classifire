// El peso 700 de Barlow Semi Condensed, solo para el logo: las demás fuentes van en main.tsx.
import '@fontsource/barlow-semi-condensed/latin-700.css'

import { type ReactNode, type RefObject, useEffect, useState } from 'react'

import { dtg } from './coordinates'

/** El logo de solo texto (16 oct, 12.ª versión de la maqueta): una barra maciza y «CLASSIFIRE» en una
 *  pieza, en Barlow Semi Condensed 700, sin descriptor. */
export function Brand() {
  return (
    <div className="brand" title="ClassiFire">
      <i aria-hidden />
      <b>CLASSIFIRE</b>
    </div>
  )
}

const now = new Intl.DateTimeFormat('es-ES', {
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
  hourCycle: 'h23',
  timeZone: 'Europe/Madrid',
})

/** La hora de ahora, para compararla con la de la imagen: «04:19:27» y su grupo fecha-hora. */
export function Clock() {
  const [time, setTime] = useState(() => new Date())
  useEffect(() => {
    const timer = setInterval(() => setTime(new Date()), 1000)
    return () => clearInterval(timer)
  }, [])
  return (
    <div className="clock" title="Ahora, para comparar con la hora de la imagen">
      {now.format(time)}
      <small>AHORA · {dtg(time)}</small>
    </div>
  )
}

interface TopBarProps {
  /** El título del incendio y debajo, en pequeño, «junto a» y la provincia. */
  title: string
  subtitle: string | null
  /** Si el desplegable de abrir u analizar está abierto. */
  opened: boolean
  onTitle: () => void
  /** El título, que abre el desplegable: pulsarlo no cuenta como pulsar fuera de él. */
  titleRef: RefObject<HTMLButtonElement | null>
  /** La búsqueda de núcleos y zonas, o nada sin análisis. */
  search: ReactNode
  /** Dónde pinta ViewTabs 2D | 3D. */
  viewSlot: (element: HTMLElement | null) => void
  /** Si se ven 2D | 3D: solo con la imagen situada en el mapa. */
  views: boolean
  /** Las fichas de estado, que en el móvil van dentro de la cabecera. */
  chips: ReactNode
}

/** La barra de arriba de B (`#b-top`): la marca, el título del incendio (el desplegable de abrir u analizar, tecla O),
 *  el reloj, la búsqueda (`/`) y 2D | 3D. */
export function TopBar({ title, subtitle, opened, onTitle, titleRef, search, viewSlot, views, chips }: TopBarProps) {
  return (
    <header className="topbar glass">
      <Brand />
      <span className="topbar-rule" aria-hidden />
      <button
        ref={titleRef}
        type="button"
        className="title-btn"
        aria-haspopup="dialog"
        aria-expanded={opened}
        title="Abrir otro resultado o analizar un par (O)"
        onClick={onTitle}
      >
        <h1>{title}</h1>
        <span className="chev" aria-hidden>
          ▼
        </span>
        {subtitle && <span className="sub">{subtitle}</span>}
      </button>
      <Clock />
      {search}
      {/* Montado siempre, para que ViewTabs tenga dónde pintar; sin mapa, escondido (ADR 0004: sin situar, el visor). */}
      <div ref={viewSlot} className="view-slot" hidden={!views} />
      {chips}
    </header>
  )
}
