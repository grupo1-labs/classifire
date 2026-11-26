import { Quaternion, Vector3 } from 'three'
import { SUN_DIRECTION } from './coords'

const sun = new Vector3()
const inverse = new Quaternion()

/**
 * Lo que gira el ala de Sentinel-2 sobre su eje (Y, el del SADM) para que sus celdas miren al Sol, como en órbita,
 * con el satélite en esa actitud (`satelliteAttitude`): deja el Sol en el plano de su normal. Con 0, las celdas
 * miran al cenit (+Z).
 */
export function wingAngle(attitude: Quaternion): number {
  sun.copy(SUN_DIRECTION).applyQuaternion(inverse.copy(attitude).invert())
  return Math.atan2(sun.x, sun.z)
}
