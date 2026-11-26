import { MathUtils, Matrix4, Quaternion, Vector3 } from 'three'
import { FPS } from '../deck/timeline'
import { EARTH_CENTER, POLE } from './coords'
import { COVER_FRAMES } from './framings'
import { ORBIT_PERIOD, satelliteAttitude, satellitePosition } from './orbit'

// La portada: Sentinel-2 da vueltas a la Tierra con la línea de su órbita (`CoverOrbit`). Es la órbita de orbit.ts
// girada alrededor del eje de los polos. Licencias visuales: el satélite va agrandado (`COVER_SATELLITE_SCALE`),
// acelerado (`COVER_LAP`) y mucho más deprisa por detrás de la Tierra que por donde se ve (`SEEN`).

/**
 * Lo que se gira la órbita de orbit.ts alrededor del eje de los polos, hacia el este. Con 0 sería la pasada del
 * 26 jul, pero la cámara de la portada está casi en su plano: se ve de canto, como una línea casi recta sobre la
 * Península, y el satélite roza el subtítulo. Girada al oeste (−25°, la vuelta siguiente) parece más una órbita,
 * porque rodea el globo por abajo, pero el satélite pasa entre el título y el subtítulo. Con 20° al este cruza el
 * globo por delante, algo curva, a la derecha de la Península (sobre Italia), y no tapa el título ni el QR.
 */
export const COVER_ORBIT_SHIFT = MathUtils.degToRad(20)

/**
 * El arco de la vuelta que se ve en la portada a 16:9, en fracción de vuelta desde la latitud del incendio (en
 * negativo, antes de llegar): el globo ocupa todo el alto, así que es lo que tarda en cruzarlo por delante, de norte
 * a sur. Es una cuarta parte de la vuelta. A 4:3 se ve también por encima y por debajo del globo.
 */
const SEEN = { from: -0.1, to: 0.16 }

/**
 * Cuántas veces más deprisa va fuera de `SEEN`: a 16:9, de salir por abajo a volver a asomar por arriba tarda unos
 * 3 s. Cambia de velocidad fuera de la vista, en `EASE` de vuelta a cada lado del arco.
 */
const FAST = 70
const EASE = 0.015

/** Dónde empieza cada vuelta: detrás de la Tierra, antes de asomar por el norte. */
const LAP_START = -0.3

const STEPS = 1024

/** El tiempo de portada que ha pasado, en fracción de vuelta, al llegar a cada punto de la vuelta (de `LAP_START`, en `STEPS` pasos). */
const elapsed = (() => {
  // lo que tarda cada paso: al revés que la velocidad, que va de FAST fuera de la vista a 1 en ella
  const weight = (u: number) =>
    1 / (FAST + (1 - FAST) * MathUtils.smoothstep(u, SEEN.from - EASE, SEEN.from) * (1 - MathUtils.smoothstep(u, SEEN.to, SEEN.to + EASE)))
  const sums = [0]
  for (let i = 0; i < STEPS; i++) sums.push(sums[i]! + weight(LAP_START + (i + 0.5) / STEPS))
  return sums.map((sum) => sum / sums[STEPS]!)
})()

/** Por dónde va en la vuelta (fracción desde `LAP_START`) cuando ha pasado esa fracción del tiempo de la vuelta. */
function lapPoint(time: number): number {
  let i = 0
  while (i < STEPS - 1 && elapsed[i + 1]! <= time) i++
  return (i + (time - elapsed[i]!) / (elapsed[i + 1]! - elapsed[i]!)) / STEPS
}

/** La fracción del tiempo de la vuelta que tarda de `LAP_START` a la latitud del incendio. */
const TO_CROSSING = elapsed[Math.round(-LAP_START * STEPS)]!

/**
 * Unos 45 s por vuelta de portada, 42 cruzando el globo; la de verdad dura 100 min (`ORBIT_PERIOD`). Justos para que
 * del cruce al final del tramo haya vueltas enteras: si la portada se queda en su último fotograma (pasados sus
 * 10 min, en `npm run snap -- portada` y en el PDF), el satélite está cruzando el globo.
 */
export const COVER_LAP = COVER_FRAMES / FPS / (Math.round(COVER_FRAMES / FPS / 45 - TO_CROSSING) + TO_CROSSING)

/** El segundo de la portada en que pasa por la latitud del incendio, a media cara del globo. */
export const COVER_CROSSING = TO_CROSSING * COVER_LAP

/** Lo que se agranda el satélite: así mide unos 100 px a 1920 de ancho, con el ala, al pasar por delante del globo. */
export const COVER_SATELLITE_SCALE = 1400

/**
 * Lo que se ve de la órbita de la portada (la escala del satélite y la opacidad de la línea) con el valor de escena
 * `orbit`. Al salir de la portada, la cámara baja hacia el satélite más deprisa de lo que él se encoge, y en pantalla
 * crecería: así se va mientras `orbit` baja de 1 a 0,85, el primer segundo de los 4 s del vuelo, antes de que la
 * cámara se le acerque.
 */
export function coverVisibility(orbit: number): number {
  return MathUtils.smoothstep(orbit, 0.85, 1)
}

const shift = new Quaternion().setFromAxisAngle(POLE, COVER_ORBIT_SHIFT)

/** El segundo de la órbita (el de orbit.ts) en ese fotograma de la portada. */
export function coverOrbitSeconds(frame: number): number {
  const laps = frame / FPS / COVER_LAP
  const whole = Math.floor(laps)
  return (whole + LAP_START + lapPoint(laps - whole)) * ORBIT_PERIOD
}

/** Dónde está el satélite de la portada en ese segundo de su órbita, a 786 km. */
export function coverSatellitePosition(seconds: number): Vector3 {
  return satellitePosition(seconds).sub(EARTH_CENTER).applyQuaternion(shift).add(EARTH_CENTER)
}

/** Su actitud, como en orbit.ts: el morro (+X) hacia donde vuela y el MSI (−Z) al nadir. */
export function coverSatelliteAttitude(seconds: number): Quaternion {
  return shift.clone().multiply(satelliteAttitude(seconds))
}

/** De los ejes de la línea de la órbita (X hacia el satélite, Y hacia donde vuela) a los del satélite (X hacia donde vuela, Z al cenit). */
const LINE_AXES = new Quaternion().setFromRotationMatrix(
  new Matrix4().makeBasis(new Vector3(0, 0, 1), new Vector3(1, 0, 0), new Vector3(0, 1, 0)),
)

/**
 * Cómo va girada la línea de la órbita en ese segundo: es un anillo en el plano XY, centrado en la Tierra, y su
 * ángulo 0 queda en el satélite y crece hacia donde vuela. Así la estela, que la línea pinta justo antes de su
 * ángulo 0, va detrás de él.
 */
export function coverLineAttitude(seconds: number): Quaternion {
  return coverSatelliteAttitude(seconds).multiply(LINE_AXES)
}
