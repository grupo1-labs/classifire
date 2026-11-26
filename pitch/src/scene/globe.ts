import { MathUtils, SphereGeometry } from 'three'
import { ecefToScene } from './coords'

export interface Area {
  west: number
  east: number
  south: number
  north: number
}

export const WHOLE_EARTH: Area = { west: -180, east: 180, south: -90, north: 90 }

/**
 * Una esfera (o el trozo entre esas longitudes y latitudes) con las coordenadas de una textura
 * equirectangular, ya colocada en la escena. three.js pone los polos en Y: girarla 90° en X la
 * deja en ECEF. Los vértices se pasan a la escena aquí, en doble precisión, y no con la matriz del
 * objeto: así no tiemblan cuando la cámara está cerca del incendio, a 63 710 unidades del centro.
 */
export function sphere(radius: number, widthSegments: number, heightSegments: number, area = WHOLE_EARTH) {
  const d = MathUtils.degToRad
  return new SphereGeometry(
    radius,
    widthSegments,
    heightSegments,
    d(area.west + 180),
    d(area.east - area.west),
    d(90 - area.north),
    d(area.north - area.south),
  )
    .rotateX(Math.PI / 2)
    .applyMatrix4(ecefToScene())
}

/** El vaivén de las nubes: ±2° hacia el este en 4 min, que al empezar son unos 3° por minuto. */
const CLOUD_SWAY = { degrees: 2, seconds: 240 }

/**
 * Lo que se han desplazado las nubes hacia el este (radianes, alrededor del eje de los polos) a los
 * `seconds` del reloj de ambiente. Van y vienen: si giraran sin tope, la portada cambiaría con la espera.
 */
export function cloudDrift(seconds: number): number {
  return MathUtils.degToRad(CLOUD_SWAY.degrees) * Math.sin((2 * Math.PI * seconds) / CLOUD_SWAY.seconds)
}
