import type { Box } from './appView'

// La Península con los tres incendios, en «¿Por qué fiarse?»: el bloque «Generaliza» se ve en el mapa.
// Cada par oficial es una marca: un punto que brilla en su sitio del globo y, en una columna a la derecha, su tarjeta
// con la miniatura de su resultado y sus cifras, unidas por una línea. Lo pinta `ThreeFires`, con el valor de escena
// `fires`, de 0 a 1.

/** Lo que deja `pitch/scripts/tres_incendios.py` en `public/fires/fires.json`, de los precalculados de la app. */
export interface FireMark {
  slug: string
  /** El centro del perímetro del incendio, en grados. */
  lon: number
  lat: number
  /** La fecha de la imagen, AAAA-MM-DD. */
  date: string
  burned_ha: number
  burned_range_ha: [number, number]
  /** La miniatura: la True Color con el área quemada y el fuego activo encima. */
  image: string
}

export interface FiresFile {
  fires: FireMark[]
}

export const FIRES_URL = '/fires/fires.json'

/**
 * Lo que dice cada marca, de norte a sur, que es el orden de sus tarjetas: el nombre y el área quemada de su
 * precalculado redondeada para decirla. Una prueba (`threeFires.test.ts`) comprueba que no se separa de él más de un
 * 2 %: al volver a precalcular, se pasa `tres_incendios.py` y se cambian aquí. `order` es cuándo se enciende: primero
 * Ávila-Madrid, el de la demo.
 */
export const FIRES = [
  { slug: 'la-mierla-2026-07-21', name: 'La Mierla', ha: 20_000, range: [17_750, 22_300], order: 2 },
  { slug: 'avila-madrid-2026-07-26', name: 'Ávila-Madrid', ha: 31_500, range: [29_200, 34_000], order: 0 },
  { slug: 'niebla-2026-08-08', name: 'Niebla', ha: 2_800, range: [2_570, 3_100], order: 1 },
] as const

/** El encendido: una marca cada `gap` segundos, y cada una tarda `fade` en encenderse del todo. */
const LIGHT = { gap: 0.4, fade: 0.6 }

/** Lo que tardan en encenderse las tres: `fires` va de 0 a 1 en estos segundos. */
export const FIRES_LIGHT_SECONDS = LIGHT.gap * (FIRES.length - 1) + LIGHT.fade

/** Cuánto se ve la marca `index` de `FIRES` con el valor de escena `fires` (0–1). Al irse, se apagan al revés. */
export function markOpacity(fires: number, index: number): number {
  const seconds = fires * FIRES_LIGHT_SECONDS - FIRES[index]!.order * LIGHT.gap
  return Math.min(Math.max(seconds / LIGHT.fade, 0), 1)
}

/**
 * La tarjeta, en rem de la presentación (16 px a 1280 de ancho y 24 a 1920; ver index.css): su ancho y alto, lo que
 * la separa del borde derecho y la distancia entre los centros de dos seguidas. Las tres, centradas en vertical.
 */
export const CARD = { width: 9, height: 10.6, right: 1.5, step: 11.4 }

/** El rem de la presentación con ese ancho de ventana, como `html { font-size: max(12px, 1.25vw) }` de index.css. */
export function remFor(width: number): number {
  return Math.max(12, width * 0.0125)
}

/** La caja de la tarjeta `slot` (0 la de más al norte) en una ventana de ese tamaño, en píxeles CSS. */
export function cardBox(slot: number, viewport: { width: number; height: number }): Box {
  const rem = remFor(viewport.width)
  const middle = (FIRES.length - 1) / 2
  return {
    left: viewport.width - (CARD.right + CARD.width) * rem,
    top: viewport.height / 2 + ((slot - middle) * CARD.step - CARD.height / 2) * rem,
    width: CARD.width * rem,
    height: CARD.height * rem,
  }
}

const MONTHS = ['ENE', 'FEB', 'MAR', 'ABR', 'MAY', 'JUN', 'JUL', 'AGO', 'SEP', 'OCT', 'NOV', 'DIC']

/** La fecha como en la maqueta: `26 JUL 2026`. */
export function shortDate(date: string): string {
  const [year, month, day] = date.split('-').map(Number) as [number, number, number]
  return `${day} ${MONTHS[month - 1]} ${year}`
}
