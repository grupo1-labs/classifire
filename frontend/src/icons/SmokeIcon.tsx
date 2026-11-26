/** La nube del icono, en el lienzo de 20 × 16: tres círculos (cx, cy, r). */
const CLOUD: readonly (readonly [number, number, number])[] = [
  [6.6, 7.4, 2.6],
  [10.4, 5.6, 3.4],
  [14, 7.8, 2.2],
]
/** El gris del humo de los datos. */
const SMOKE = 'rgb(220,220,220)'

/** «Bajo el humo» (la maqueta del cliente final, 13.ª versión, `ICONO_HUMO`): una nube y dos líneas de bruma debajo, el
 *  «smog» de los iconos del tiempo, en el gris del humo. Sustituye a la etiqueta «HUMO» de la lista. */
export function SmokeIcon({ label = 'bajo el humo' }: { label?: string }) {
  return (
    <svg className="smoke-icon" viewBox="0 0 20 16" role="img" aria-label={label}>
      <g fill={SMOKE}>
        {CLOUD.map(([cx, cy, r]) => (
          <circle key={cx} cx={cx} cy={cy} r={r} />
        ))}
        <rect x="6.6" y="6.6" width="7.4" height="3.4" />
      </g>
      <path d="M3 12.6h9.4M7.2 15h9.6" stroke={SMOKE} strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  )
}
