import { PerspectiveCamera, Vector3 } from 'three'
import { applyCenter, lensToFov, toVector, upFor, type Framing } from '../deck/framing'

// Para las pruebas: la cámara de un encuadre y dónde cae algo en su pantalla, como en la presentación.

/** La cámara de un encuadre, con ese ancho/alto (16:9 si no se dice) y su centro de perspectiva. */
export function cameraFor(framing: Framing, aspect = 16 / 9): PerspectiveCamera {
  const camera = new PerspectiveCamera(lensToFov(framing.lens, aspect), aspect, 0.1, 1e6)
  applyCenter(camera, framing.center)
  const position = toVector(framing.position)
  const target = toVector(framing.target)
  camera.position.copy(position)
  camera.up.copy(framing.up ? toVector(framing.up) : upFor(position, target))
  camera.lookAt(target)
  camera.updateMatrixWorld()
  return camera
}

/** Dónde cae un punto en la pantalla: x de −1 (izquierda) a 1 (derecha), y de −1 (abajo) a 1 (arriba) y z < 1 si está delante. */
export function onScreen(framing: Framing, point: Vector3, aspect = 16 / 9): Vector3 {
  return point.clone().project(cameraFor(framing, aspect))
}

/** Dónde cortan el suelo (z = 0) las cuatro esquinas del encuadre. */
export function groundCorners(framing: Framing, aspect = 16 / 9): Vector3[] {
  const camera = cameraFor(framing, aspect)
  const position = toVector(framing.position)
  return [
    [-1, -1],
    [1, -1],
    [-1, 1],
    [1, 1],
  ].map(([x, y]) => {
    const direction = new Vector3(x, y, 0.5).unproject(camera).sub(position).normalize()
    return position.clone().addScaledVector(direction, -position.z / direction.z)
  })
}
