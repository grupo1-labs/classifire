import { kindColor } from './styles'
import type { Hover } from './useZoneHover'

/** Px entre el puntero y el tooltip, y su ancho máximo. */
const TOOLTIP_OFFSET = 12
const TOOLTIP_MAX_WIDTH = 320

/** Las zonas bajo el puntero, cada una con su nivel y sus motivos. Se abre hacia el centro de la vista y nunca es
 *  más ancho que la mitad: no se sale por los lados, y hacia arriba o hacia abajo tiene al menos media vista. */
export function ZoneTooltip({ hover: { x, y, lines }, width, height }: { hover: Hover; width: number; height: number }) {
  return (
    <div
      role="tooltip"
      className="pointer-events-none absolute z-20 flex flex-col gap-1.5 rounded bg-black/80 px-2 py-1.5 text-xs text-white shadow"
      style={{
        maxWidth: Math.min(TOOLTIP_MAX_WIDTH, width / 2 - TOOLTIP_OFFSET),
        ...(x > width / 2 ? { right: width - x + TOOLTIP_OFFSET } : { left: x + TOOLTIP_OFFSET }),
        ...(y > height / 2 ? { bottom: height - y + TOOLTIP_OFFSET } : { top: y + TOOLTIP_OFFSET }),
      }}
    >
      {lines.map(([text, kind]) => (
        <div key={text} className="flex gap-1.5">
          <span className="mt-0.5 inline-block h-2.5 w-2.5 shrink-0 rounded-sm" style={{ background: kindColor(kind) }} />
          <span className="whitespace-pre-line">{text}</span>
        </div>
      ))}
    </div>
  )
}
