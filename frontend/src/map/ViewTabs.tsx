import type { ReactNode } from 'react'
import { createPortal } from 'react-dom'

import type { Analysis } from '@/api/types'

export type Tab = 'image' | 'map'

/** Lo que el mapa abierto da a 2D | 3D de la cabecera: su vista y cómo se cambia. La cámara es del mapa. */
export interface MapViewControl {
  /** Si la cámara está inclinada: la vista 3D. */
  terrainView: boolean
  /** Por qué no hay vista 3D (se busca el relieve, o no lo hay), o null si la hay. */
  no3dReason: string | null
  /** 2D: desde arriba y con el norte arriba. */
  to2d(): void
  /** 3D: inclinada sobre el relieve. */
  to3d(): void
}

interface ViewTabsProps {
  analysis: Analysis
  /** El visor de la imagen, con su cortina: lo que se ve sin situar en el mapa. */
  image: ReactNode
  /** El mapa: lo que se ve situado en el mapa. */
  map: ReactNode
  /** Ya no cambia nada: el mapa se ve siempre que lo hay. Se queda para que App no cambie la llamada. */
  openMap?: number
  /** Ya no se llama: no hay pestañas que elegir. Se queda para que App no cambie la llamada. */
  onTab?: (tab: Tab) => void
  /** Dónde se pintan 2D | 3D: la barra de arriba. Sin él, encima del mapa. */
  tabsTarget?: HTMLElement | null
  /** La vista del mapa, que App recibe del mapa montado; null mientras no lo hay. */
  viewControl?: MapViewControl | null
}

/** El mapa o el visor de un análisis abierto, como la variante B de la maqueta del cliente final: situado en
 *  el mapa, solo el mapa, con 2D | 3D en la barra de arriba (`tabsTarget`); las imágenes del par se ven en «Fondo» y
 *  con «Comparar». Sin situar (escenario 1, ADR 0004), el visor, sin nada en la barra. Si la georreferencia llega
 *  después (el registro acaba tras el resultado básico), pasa al mapa; y si se va (se rehace un análisis a medias),
 *  vuelve el visor. Una cámara que manda la presentación la pone el mapa en cuanto lo hay. */
export function ViewTabs({ analysis, image, map, tabsTarget, viewControl = null }: ViewTabsProps) {
  const withMap = analysis.georeference != null
  const terrainView = viewControl?.terrainView ?? false

  const views = withMap && (
    <div role="group" aria-label="Vista del mapa" className="flex">
      <button
        type="button"
        aria-pressed={!terrainView}
        disabled={!viewControl}
        title="Vista desde arriba, con el norte arriba (T)"
        onClick={() => viewControl?.to2d()}
      >
        2D
      </button>
      <button
        type="button"
        aria-pressed={terrainView}
        disabled={!viewControl || viewControl.no3dReason !== null}
        title={viewControl?.no3dReason ?? 'Vista inclinada sobre el relieve (T)'}
        onClick={() => viewControl?.to3d()}
      >
        3D
      </button>
    </div>
  )

  return (
    <div className="flex h-full flex-col">
      {views && (tabsTarget ? createPortal(views, tabsTarget) : views)}
      <div className="relative min-h-0 flex-1">
        <div role="region" aria-label={withMap ? 'Mapa' : 'Visor'} className="absolute inset-0">
          {withMap ? map : image}
        </div>
      </div>
    </div>
  )
}
