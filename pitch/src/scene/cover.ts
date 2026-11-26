import { Vector3, type Camera } from 'three'
import { SURROUNDINGS, SURROUNDINGS_FEATHER, altitude, curvatureDrop } from './coords'

/**
 * Hasta qué altura de la cámara el suelo (el entorno, la escena y el parche del oeste) se ve del todo; desde ahí hasta
 * `to` se apaga, y desde el espacio solo queda la Tierra de la NASA (`follow`, en Terrain.tsx).
 */
export const GROUND_FADE = { from: 6000, to: 12000 }

/** Medio lado de la parte opaca del entorno, en fracción del lado: un 1 % menos que sin su borde, por el filtrado de su máscara. */
const SOLID_HALF = 0.5 - SURROUNDINGS_FEATHER - 0.01

/**
 * La parte del entorno que tapa lo que tiene debajo: sin el borde que se funde con el globo (`SURROUNDINGS_FEATHER`) y
 * con un margen. Su máscara de dato (entorno-26jul-datos.png) es blanca entera, así que dentro de esto el entorno es
 * opaco.
 */
export const SOLID_SURROUNDINGS = {
  west: SURROUNDINGS.center.x - SURROUNDINGS.width * SOLID_HALF,
  east: SURROUNDINGS.center.x + SURROUNDINGS.width * SOLID_HALF,
  south: SURROUNDINGS.center.y - SURROUNDINGS.height * SOLID_HALF,
  north: SURROUNDINGS.center.y + SURROUNDINGS.height * SOLID_HALF,
}

/**
 * Un plano por debajo de todo el entorno opaco: su suelo sigue la curvatura de la Tierra y en las esquinas baja unas 22
 * unidades. Con el relieve aplanado (la transición a la app) queda en z = 1, también por encima.
 */
export const FLOOR =
  -curvatureDrop(
    Math.max(-SOLID_SURROUNDINGS.west, SOLID_SURROUNDINGS.east),
    Math.max(-SOLID_SURROUNDINGS.south, SOLID_SURROUNDINGS.north),
  ) - 2

const CORNERS = [
  [-1, -1],
  [1, -1],
  [-1, 1],
  [1, 1],
] as const

const ray = new Vector3()

/**
 * Si el suelo del entorno, opaco, llena todo el encuadre. Entonces lo que queda debajo o detrás no se ve y no hace
 * falta pintarlo: la Tierra y la Península de la NASA, las nubes (alrededor de la escena están despejadas), el brillo
 * de la atmósfera y el cielo.
 *
 * Mira dónde cortan el plano `FLOOR` las cuatro esquinas del encuadre. Si las cuatro y la cámara caen sobre la parte
 * opaca del entorno, todo lo que se ve cae en ella: lo que ve cada rayo es el primer suelo que corta, entre la cámara y
 * el plano, y el encuadre corta el plano en el cuadrilátero de sus esquinas. Si una esquina mira por encima del
 * horizonte, no corta el plano y la respuesta es no.
 */
export function surroundingsFillView(camera: Camera): boolean {
  if (altitude(camera.position) > GROUND_FADE.from) return false
  const { west, east, south, north } = SOLID_SURROUNDINGS
  const solid = (x: number, y: number) => x > west && x < east && y > south && y < north
  const { x, y, z } = camera.position
  if (!solid(x, y) || z <= FLOOR) return false
  // la cámara se ha movido en este fotograma y three aún no ha rehecho su matriz (lo hace al pintar)
  camera.updateMatrixWorld()
  for (const [u, v] of CORNERS) {
    ray.set(u, v, 0.5).unproject(camera).sub(camera.position)
    if (ray.z >= 0) return false
    const t = (FLOOR - z) / ray.z
    if (!solid(x + ray.x * t, y + ray.y * t)) return false
  }
  return true
}
