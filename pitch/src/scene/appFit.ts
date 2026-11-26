import type { BufferGeometry, Mesh } from 'three'
import { appLink, type TransitionEnd } from '../app/appLink'
import { toMapShape, withMapShape } from './mapFrame'
import type { HeightAt } from './relief'

// Cómo encaja la escena con la app en la transición, según dónde acabe: en su visor (2D, como siempre) o en su vista 3D
//Se decide aquí, una vez: el suelo (Terrain.tsx), nuestras capas (AnalysisLayers.tsx)
// y el barrido (sweep.ts) solo preguntan a `appFit`.

/** Lo que cambia en la escena según dónde acabe la transición. `amount` es el valor de escena `app` (0–1). */
export interface AppFit {
  /** 1 si acaba en la vista 3D: el suelo va sin la cortina del visor y con el color de la imagen de su mapa (`uTerrainView`). */
  terrainView: 0 | 1
  /** La forma que se le añade a un trozo de suelo (o a nuestras capas) al crearlo: en 3D, la del mapa (`withMapShape`). */
  shape: <G extends BufferGeometry>(geometry: G, heightAt: HeightAt) => G
  /** Lleva un trozo de suelo a la app: en 2D lo aplana sobre el visor; en 3D, al suelo del mapa, con su relieve. */
  fit: (mesh: Mesh, amount: number) => void
  /** Cuánto queda de un trozo de suelo sin imagen real (el del oeste): en 3D se va y deja la del entorno. */
  withoutRealImage: (amount: number) => number
  /** Si el entorno deja de pintarse bajo la escena: en 3D van a la misma altura y su malla, más gruesa, asomaría. */
  hidesUnderScene: (amount: number) => boolean
  /** Si la flecha del humo deja paso a la del visor (2D). En 3D se va sin más: la del mapa llega con la app. */
  viewerArrow: boolean
}

/** Aplana una malla de `flatteningPlane` (0 = con relieve, 1 = plano). */
export function flatten(mesh: Mesh, amount: number) {
  mesh.morphTargetInfluences![0] = amount
}

const FITS: Record<TransitionEnd, AppFit> = {
  '2d': {
    terrainView: 0,
    shape: (geometry) => geometry,
    fit: flatten,
    withoutRealImage: () => 1,
    hidesUnderScene: () => false,
    viewerArrow: true,
  },
  '3d': {
    terrainView: 1,
    shape: withMapShape,
    fit: toMapShape,
    withoutRealImage: (amount) => 1 - amount,
    hidesUnderScene: (amount) => amount > 0,
    viewerArrow: false,
  },
}

/** Cómo encaja la escena con la app en esta presentación: el de su URL al cargar (`appLink.end`). */
export const appFit: AppFit = FITS[appLink.end]
