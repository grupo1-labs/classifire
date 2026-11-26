// La presentación es una película en fotogramas, como la escena de Blender de la 3D-02: cada
// diapositiva reproduce un tramo y se queda quieta en su último fotograma hasta que se avanza.

/** Fotogramas por segundo de construir.py. */
export const FPS = 24

/**
 * El reloj de la presentación, en ms: el instante del fotograma que se pinta (el del rAF), el mismo
 * para todo lo que se lee en él. Con `performance.now()`, la cámara y el satélite, que se leen en
 * momentos distintos del fotograma, iban con tiempos distintos: en el cierre, el satélite va a 75
 * unidades/s y la cámara a unos 20 m, así que cada ms de diferencia lo movía unos 5 px, y temblaba.
 * Sin documento (las pruebas, en node), `performance.now()`.
 */
export function frameNow(): number {
  const time = typeof document === 'undefined' ? null : document.timeline.currentTime
  return typeof time === 'number' ? time : performance.now()
}

/** suavizar() de construir.py: smoothstep con la entrada recortada a [0, 1]. */
export function smooth(x: number): number {
  const t = Math.min(Math.max(x, 0), 1)
  return t * t * (3 - 2 * t)
}

/**
 * Cuánto ha avanzado un fundido de `duration` segundos cuando han pasado `elapsed` (0–1, con la curva
 * de `smooth`). Con 0 s es un corte. Lo usan la cámara y los valores de escena al cambiar de diapositiva.
 */
export function blendProgress(elapsed: number, duration: number): number {
  return duration > 0 ? smooth(elapsed / duration) : 1
}

/** El progreso del fundido al entrar en una diapositiva, con la espera de su `hold` delante. */
export function slideBlendProgress(slide: { blend?: number; hold?: number }, elapsed: number, fallback: number): number {
  return blendProgress(Math.max(0, elapsed - (slide.hold ?? 0)), slide.blend ?? fallback)
}

/**
 * Una clave: fotograma, valor y cómo se va hasta la siguiente. Con `linear`, a velocidad constante; con
 * `out`, sale al doble de la velocidad media y frena hasta pararse en ella.
 */
export type Key = readonly [frame: number, value: number, interpolation?: 'linear' | 'out']

export type Keys = readonly Key[]

/**
 * El valor de una propiedad animada con claves (fotograma, valor), como claves() de construir.py.
 * Entre dos claves se suaviza, que es lo que hacen las curvas Bézier por defecto de Blender. Desde una
 * clave `linear` se va a velocidad constante, como la órbita del satélite en construir.py, y desde una
 * `out`, frenando, como la pasada del cierre.
 */
export function animate(frame: number, keys: Keys): number {
  let previous = keys[0]
  if (!previous || frame <= previous[0]) return previous?.[1] ?? 0
  for (const key of keys) {
    if (frame <= key[0]) {
      const k = (frame - previous[0]) / (key[0] - previous[0])
      const eased = previous[2] === 'linear' ? k : previous[2] === 'out' ? 1 - (1 - k) ** 2 : smooth(k)
      return previous[1] + (key[1] - previous[1]) * eased
    }
    previous = key
  }
  return previous[1]
}
