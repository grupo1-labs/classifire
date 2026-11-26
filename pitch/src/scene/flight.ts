import { Quaternion, type Vector3 } from 'three'
import { EARTH_CENTER, EARTH_RADIUS } from './coords'

/**
 * Por dónde va la cámara de un encuadre a otro, como un "vuela a" de Google Earth: rodea la Tierra
 * por el arco de gran círculo y la altura cambia en progresión geométrica, así que el acercamiento
 * se ve igual de rápido a 10 000 km que a 50 km. En línea recta, casi todo el viaje pasaría lejos y
 * los últimos kilómetros, de golpe.
 */
export function globeFlight(from: Vector3, to: Vector3, k: number): Vector3 {
  const a = from.clone().sub(EARTH_CENTER)
  const b = to.clone().sub(EARTH_CENTER)
  const altitudeFrom = Math.max(a.length() - EARTH_RADIUS, 1)
  const altitudeTo = Math.max(b.length() - EARTH_RADIUS, 1)
  const height = altitudeFrom * (altitudeTo / altitudeFrom) ** k
  const turn = new Quaternion().setFromUnitVectors(a.normalize(), b.normalize())
  const direction = a.applyQuaternion(new Quaternion().slerp(turn, k))
  return EARTH_CENTER.clone().addScaledVector(direction, EARTH_RADIUS + height)
}
