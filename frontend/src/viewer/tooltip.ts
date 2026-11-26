import type { LayerKind, Level, Reason } from '@/api/types'
import { KIND_LABEL, levelLabel } from '@/measures/format'

export const REASON_TEXT: Record<Reason, string> = {
  clipped: 'B12 recortado a 255 en el render: solo sabemos que brillaba más que el tope',
  jpeg: 'la compresión JPEG altera los valores',
  edge: 'en el borde de la mancha, donde se concentra el error',
  under_smoke: 'bajo el humo: el True Color no ve el suelo',
  growth_only: 'solo por crecimiento desde una semilla, sin firma propia',
  gap_filled: 'añadido al cerrar huecos pequeños (cierre de 40 m)',
}

export interface ZoneInfo {
  kind: LayerKind
  level: Level
  reasons: Reason[]
}

const capitalize = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)

/** "Área quemada · Posible" y, si los hay, los motivos de la zona. */
export function zoneText({ kind, level, reasons }: ZoneInfo): string {
  const head = `${KIND_LABEL[kind]} · ${capitalize(levelLabel(kind, level))}`
  if (reasons.length === 0) return head
  return `${head}\n${reasons.map((r) => `· ${REASON_TEXT[r]}`).join('\n')}`
}
