import type { Background } from '../basemap'

/** Los dos lados de Comparar: a la izquierda de la cortina, el fondo del mapa principal; a la derecha, el del
 *  segundo mapa. */
export interface CompareSides {
  left: Background
  right: Background
}

/** Los lados al abrir Comparar, como la maqueta del cliente final: a la izquierda, el fondo que había (`current`); a la
 *  derecha, la imagen sin humo o, si el fondo ya era esa, la ortofoto; sin ellas, la True Color. Nunca el mismo fondo a
 *  los dos lados si el análisis tiene otro: con la True Color de fondo y sin imagen sin humo, la ortofoto. */
export function defaultSides(current: Background, available: readonly Background[]): CompareSides {
  const order: Background[] =
    current === 'smoke_free'
      ? ['orthophoto', 'true_color', 'swir']
      : ['smoke_free', 'true_color', 'orthophoto', 'swir']
  const right = order.find((side) => side !== current && available.includes(side)) ?? current
  return { left: current, right }
}

/** Un atajo de Comparar: dos fondos que se miran juntos, con su botón. */
export interface CompareShortcut {
  label: string
  title: string
  sides: CompareSides
}

/** Los dos atajos de la maqueta, los que tiene el análisis (IDEA, «La app, desde la maqueta»): «True Color | SWIR», las
 *  dos imágenes del reto; y «Antes | Ahora», la ortofoto, de antes del incendio, con la imagen sin humo o, sin ella, la
 *  True Color. «Antes» es la True Color de la escena anterior o, sin ella, la ortofoto: la app aún no tiene la escena
 *  anterior entre los fondos, y cuando la tenga va aquí delante. */
export function compareShortcuts(available: readonly Background[]): CompareShortcut[] {
  const has = (side: Background) => available.includes(side)
  const now: Background = has('smoke_free') ? 'smoke_free' : 'true_color'
  return [
    ...(has('true_color') && has('swir')
      ? [
          {
            label: 'True Color | SWIR',
            title: 'Las dos imágenes del reto: True Color a la izquierda y SWIR a la derecha',
            sides: { left: 'true_color', right: 'swir' } as const,
          },
        ]
      : []),
    ...(has('orthophoto') && has(now)
      ? [
          {
            label: 'Antes | Ahora',
            title: `La ortofoto, de antes del incendio, y la imagen ${now === 'smoke_free' ? 'sin humo' : 'True Color'}`,
            sides: { left: 'orthophoto', right: now } as const,
          },
        ]
      : []),
  ]
}
