import type { Timings } from '@/api/types'

export const STAGE_LABEL: Record<Exclude<keyof Timings, 'total'>, string> = {
  read: 'Lectura',
  scene: 'Escena',
  detectors: 'Detectores',
  measures: 'Medidas',
  write: 'Escritura',
}

/** Segundos en castellano: "6,2 s"; por debajo de 1 s, dos decimales ("0,35 s"). */
export function formatSeconds(seconds: number): string {
  const digits = seconds < 1 ? 2 : 1
  return `${seconds.toLocaleString('es-ES', { minimumFractionDigits: digits, maximumFractionDigits: digits })} s`
}

export function timingRows(timings: Timings): { label: string; seconds: number; share: number }[] {
  return (Object.keys(STAGE_LABEL) as (keyof typeof STAGE_LABEL)[]).map((key) => ({
    label: STAGE_LABEL[key],
    seconds: timings[key],
    share: timings.total > 0 ? timings[key] / timings.total : 0,
  }))
}
