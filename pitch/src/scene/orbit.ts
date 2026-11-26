import { MathUtils, Matrix4, Quaternion, Vector3 } from 'three'
import { EARTH_CENTER, EARTH_RADIUS, K, ORBIT_ALTITUDE } from './coords'

// La órbita de Sentinel-2: un círculo alrededor del centro de la Tierra que pasa sobre la escena
// en el segundo 0. No tiene en cuenta que la Tierra gira debajo (0,25° por minuto). La usan el
// cierre y la pasada con el barrido SWIR, que elige su segundo de partida.

/** Hacia donde vuela el satélite sobre la escena: traza descendente, rumbo 193° (hacia el SSO). */
export const TRACK = new Vector3(Math.sin(MathUtils.degToRad(193)), Math.cos(MathUtils.degToRad(193)), 0)

/** A la derecha de donde vuela (al ONO): perpendicular al plano de la órbita, así que no cambia en toda la vuelta. */
export const ACROSS = TRACK.clone().cross(new Vector3(0, 0, 1))

/** El ancho de la franja que ve el MSI: 290 km. */
export const SWATH_WIDTH = 290_000 * K

/** 7,5 km/s a 1:100: una vuelta en unos 100 min. */
const SPEED = 75
const ORBIT_RADIUS = EARTH_RADIUS + ORBIT_ALTITUDE
const ZENITH = new Vector3(0, 0, 1)

/** Lo que tarda en dar una vuelta, en segundos: unos 100 min. */
export const ORBIT_PERIOD = (2 * Math.PI * ORBIT_RADIUS) / SPEED

/** La vertical del satélite (desde el centro de la Tierra) y hacia donde vuela, en ese segundo. */
function axes(seconds: number) {
  const a = (SPEED * seconds) / ORBIT_RADIUS
  return {
    up: ZENITH.clone().multiplyScalar(Math.cos(a)).addScaledVector(TRACK, Math.sin(a)),
    forward: TRACK.clone().multiplyScalar(Math.cos(a)).addScaledVector(ZENITH, -Math.sin(a)),
  }
}

/** Dónde está el satélite: sobre la vertical de la escena en el segundo 0, a 786 km. */
export function satellitePosition(seconds: number): Vector3 {
  return EARTH_CENTER.clone().addScaledVector(axes(seconds).up, ORBIT_RADIUS)
}

/**
 * Un punto de la línea de barrido, en los ejes del satélite (X hacia donde vuela, Y a su izquierda y Z
 * al cenit): el MSI es de barrido lineal (*push-broom*) y ve una línea de 290 km perpendicular a la
 * traza, bajo el satélite. `side` va de −1 (al ONO, a su derecha) a 1 (al ESE); `lift` la sube sobre la
 * superficie y `along` la mueve a lo largo de la traza. Con ella se pinta la franja (`Sentinel2`).
 */
export function swathPoint(side: number, lift = 0, along = 0): Vector3 {
  const angle = (side * SWATH_WIDTH) / 2 / EARTH_RADIUS
  const radius = EARTH_RADIUS + lift
  return new Vector3(along, radius * Math.sin(angle), radius * Math.cos(angle) - ORBIT_RADIUS)
}

/** Los dos extremos de la línea de barrido en ese segundo, sobre la superficie: primero el del ESE. */
export function swathEnds(seconds: number): [Vector3, Vector3] {
  const position = satellitePosition(seconds)
  const attitude = satelliteAttitude(seconds)
  const end = (side: number) => swathPoint(side).applyQuaternion(attitude).add(position)
  return [end(1), end(-1)]
}

/**
 * A qué distancia del centro de la escena cruza la línea de barrido su suelo en ese segundo, a lo
 * largo de la traza (en el plano este-norte de la escena, el de su terreno): negativa antes de llegar,
 * al norte. Lo que queda por debajo ya lo ha visto el satélite.
 */
export function scanAlong(seconds: number): number {
  return EARTH_RADIUS * Math.sin((SPEED * seconds) / ORBIT_RADIUS)
}

/** Vuela con el morro (+X local) hacia donde va y el MSI (−Z local) hacia el centro de la Tierra. */
export function satelliteAttitude(seconds: number): Quaternion {
  const { up, forward } = axes(seconds)
  return new Quaternion().setFromRotationMatrix(new Matrix4().makeBasis(forward, up.clone().cross(forward), up))
}
