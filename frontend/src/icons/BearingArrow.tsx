/** Una flecha que apunta hacia `degrees` (0 = arriba, el norte), en el color del texto: el rumbo de un núcleo o hacia
 *  dónde va el humo. */
export function BearingArrow({ degrees }: { degrees: number }) {
  return (
    <svg viewBox="0 0 16 16" aria-hidden="true" style={{ transform: `rotate(${degrees}deg)` }}>
      <path d="M8 1.5 12 12 8 9.6 4 12z" fill="currentColor" />
    </svg>
  )
}

/** La lupa de la búsqueda. */
export function SearchIcon() {
  return (
    <svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.6">
      <circle cx="10.5" cy="10.5" r="6" />
      <path d="m15 15 5 5" />
    </svg>
  )
}
