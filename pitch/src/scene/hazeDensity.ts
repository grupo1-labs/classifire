import { MathUtils, type Vector3 } from 'three'
import { altitude } from './coords'

/**
 * La densidad de la bruma (`Haze`) para una cámara en `position`. Lo que importa es el aire que se
 * atraviesa: hacia abajo se cruza poco, aunque se esté alto; hacia el horizonte, mucho. Con la
 * densidad inversa a la altura, mirar al suelo da siempre una bruma ligera (2–8 % en el incendio) y el
 * horizonte se pierde. Más, y el mapa se blanquea como si se entrara en una niebla. Desde el espacio se
 * quita para que la Tierra se vea nítida. La altura es sobre la Tierra, no la z de la escena: el
 * cierre la rodea.
 */
export function hazeDensity(position: Vector3): number {
  const height = Math.max(altitude(position), 50)
  return (0.11 / height) * (1 - MathUtils.smoothstep(height, 3000, 6000))
}
