import { createContext, use, type ComponentType } from 'react'
import type { FramingAt } from './framing'
import type { Keys } from './timeline'

/** Segundos de `blend` cuando la diapositiva no dice nada. */
export const DEFAULT_BLEND = 1.2

/**
 * Lo que una diapositiva puede cambiar en la escena, además de la cámara (ver `useSceneValue`):
 * - `analysis`: cuántas de nuestras capas han entrado sobre el terreno, una por unidad (ver scene/analysisLayers.ts);
 * - `comparison`: nuestra área quemada frente a Copernicus EMS, sobre el terreno;
 * - `pass`: dónde va Sentinel-2, en segundos de su pasada (0 = sobre la escena; ver scene/orbit.ts);
 * - `swath`: la franja que ve el MSI desde el satélite y su línea de barrido en el globo;
 * - `swir`: lo que el satélite ya ha visto (lo que ha dejado atrás su línea de barrido) sale en SWIR y sin humo;
 * - `smokeCleared`: el humo 3D y su sombra se han ido (desde la clave), pase lo que pase con la línea;
 * - `app`: la escena encaja con la app: el relieve se aplana y el suelo vuelve a la imagen real, como
 *   la enseña el visor. Solo si la app está arrancada (ver `useAppValue`);
 * - `orbit`: Sentinel-2 da vueltas a la Tierra, agrandado, con la línea de su órbita (la portada; ver scene/coverOrbit.ts);
 * - `fires`: las marcas de los tres pares oficiales sobre la Península, que se encienden una tras otra
 *   («¿Por qué fiarse?»; ver scene/threeFires.ts).
 */
export type SceneValue = 'analysis' | 'comparison' | 'pass' | 'swath' | 'swir' | 'smokeCleared' | 'app' | 'orbit' | 'fires'

export interface Slide {
  /** Va en la URL (`#orbita`) y en las capturas (`npm run snap -- orbita@120`). */
  id: string
  /** Tramo de la película que se reproduce al entrar, en fotogramas. Con los dos iguales, queda quieta. */
  frames: readonly [from: number, to: number]
  /** Dónde está la cámara: un encuadre fijo o uno que cambia con el fotograma. */
  framing: FramingAt
  /** Segundos que tarda la cámara en pasar de donde estaba al encuadre de esta diapositiva. 0 = corte. */
  blend?: number
  /**
   * Segundos que la cámara y los valores de escena se quedan quietos antes de empezar el `blend`. Es para la vuelta
   * desde la app: mientras la app se funde, la escena está en su misma cámara y el fundido no se nota; si volara ya,
   * se verían a la vez la app quieta y la escena moviéndose.
   */
  hold?: number
  /** Lo que se ve encima de la escena: títulos, cifras, imágenes. */
  overlay?: ComponentType
  /** Cuánto se oscurece la escena bajo la capa HTML (0–1), para leer una diapositiva de texto. */
  dim?: number
  /**
   * Lo que la diapositiva enciende en la escena, con claves sobre su tramo (0 = apagado, 1 = del
   * todo; `pass` va en segundos). Lo que no nombra vale 0. Al cambiar de diapositiva se funde en los
   * segundos de `blend`.
   */
  scene?: Partial<Record<SceneValue, Keys>>
  /**
   * Los valores de escena que no se funden al entrar: saltan ya al de la diapositiva. Es para `pass`
   * en las diapositivas cuya cámara sigue al satélite (Sentinel-2 y el cierre): así el satélite y su
   * franja aparecen donde empieza su tramo y solo van hacia delante, y la cámara vuela hacia donde
   * está de verdad. El salto no se ve: al empezar el fundido, el satélite está a 786 km, fuera de
   * cuadro, y la franja aún no se ve. Lo ya visto del suelo no salta (`Sweep`, en sweep.ts): se funde.
   */
  cut?: readonly SceneValue[]
}

export interface Deck {
  slides: readonly Slide[]
  index: number
  /** Sube cada vez que se entra en una diapositiva, también al volver a la misma (Inicio en la portada, que la reinicia). */
  entry: number
  slide: Slide
  /** Va a esa diapositiva. Con `restart`, aunque ya se esté en ella: vuelve a empezar su tramo. */
  go: (index: number, restart?: boolean) => void
  /** El fotograma del tramo de la diapositiva, con decimales: para los movimientos de cámara y lo que se anima con claves. */
  playhead: () => number
  /** Segundos desde que arrancó la presentación, sin cortes entre diapositivas: para lo que se mueve mientras se habla (el humo, una deriva lenta). */
  time: () => number
  /** Con `?f=` (y `?t=`) no avanza nada y la cámara no hace transiciones: es para las capturas. Anima con `playhead` y `time`, nunca con el reloj de three.js, para que esto lo congele todo. */
  frozen: boolean
  /** Modo libre (tecla C): la cámara se mueve con el ratón para buscar encuadres. */
  free: boolean
  /** Los FPS en una esquina (tecla S), para medir en el portátil de la final. */
  stats: boolean
}

export const DeckContext = createContext<Deck | null>(null)

export function useDeck(): Deck {
  const deck = use(DeckContext)
  if (!deck) throw new Error('useDeck va dentro de <DeckProvider>')
  return deck
}
