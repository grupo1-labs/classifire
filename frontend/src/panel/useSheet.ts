import { useEffect, useState } from 'react'

/** La hoja de abajo del móvil (la columna): baja, media o alta. */
export type Sheet = 'low' | 'mid' | 'high'

/** Sus alturas: en px la baja; en parte de la pantalla, las otras (la maqueta del cliente final). */
const HEIGHT: Record<Sheet, number> = { low: 168, mid: 0.5, high: 0.86 }
const NEXT: Record<Sheet, Sheet> = { low: 'mid', mid: 'high', high: 'low' }
/** Arrastrada, ni más baja que esto ni a menos de esto de arriba. */
const MIN_PX = 120
const TOP_GAP_PX = 90

export interface SheetState {
  /** Lo que mide ahora, en px: la de su altura o, mientras se arrastra, la del dedo. */
  height: number
  dragging: boolean
  /** Lo que mide mientras se arrastra; null al soltarla. */
  drag: (height: number | null) => void
  /** Al soltarla: sin moverla, pasa a la altura siguiente; movida, a la más cercana. */
  release: (height: number, moved: boolean) => void
  /** A la altura baja: al elegir algo, encima queda su ficha. */
  lower: () => void
}

export function useSheet(): SheetState {
  const [sheet, setSheet] = useState<Sheet>('low')
  const [dragged, setDragged] = useState<number | null>(null)
  const [viewport, setViewport] = useState(() => (typeof innerHeight === 'number' ? innerHeight : 800))
  useEffect(() => {
    const resize = () => setViewport(innerHeight)
    window.addEventListener('resize', resize)
    return () => window.removeEventListener('resize', resize)
  }, [])
  const px = (which: Sheet) => (HEIGHT[which] > 1 ? HEIGHT[which] : Math.round(viewport * HEIGHT[which]))
  return {
    height: dragged ?? px(sheet),
    dragging: dragged !== null,
    drag: (height) => setDragged(height === null ? null : Math.max(MIN_PX, Math.min(viewport - TOP_GAP_PX, height))),
    release: (height, moved) => {
      if (!moved) return setSheet((s) => NEXT[s])
      const sheets = ['low', 'mid', 'high'] as const
      setSheet(sheets.reduce((best, s) => (Math.abs(px(s) - height) < Math.abs(px(best) - height) ? s : best)))
    },
    lower: () => setSheet('low'),
  }
}
