import { useTexture } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { useMemo, useRef } from 'react'
import { BackSide, SRGBColorSpace, type Group } from 'three'
import { EARTH_RADIUS, K } from './coords'
import { surroundingsFillView } from './cover'
import { sphere, type Area } from './globe'
import { createGlowMaterial } from './glowMaterial'
import { feather, paintedMap } from './maps'

/** La Península a más resolución (1,85 km/px): el recorte de texturas.py de la 3D-02. */
const IBERIA: Area = { west: -14, east: 8, south: 33, north: 47 }
const ATMOSPHERE_HEIGHT = 100_000 * K

/**
 * La Tierra de la NASA (Blue Marble, julio), la Península a más resolución y el brillo de la atmósfera. Cuando el
 * entorno Sentinel-2 llena el encuadre (el incendio, el problema y lo que va en vertical sobre la escena), todo esto
 * queda debajo o detrás de él y no se pinta.
 */
export function Earth() {
  const [earthMap, iberiaMap] = useTexture(['/textures/tierra.jpg', '/textures/iberia.jpg'], (textures) => {
    for (const t of textures) {
      t.colorSpace = SRGBColorSpace
      t.anisotropy = 8
    }
  })
  const earth = useRef<Group>(null)
  const parts = useMemo(
    () => ({
      globe: sphere(EARTH_RADIUS, 384, 192),
      iberia: sphere(EARTH_RADIUS + 0.5, 128, 96, IBERIA),
      // el borde del recorte se funde con el globo, como en construir.py (4–5 % por lado)
      feather: paintedMap(256, 256, (u, v) => feather(u, v, 0.04, 0.05)),
      atmosphere: sphere(EARTH_RADIUS + ATMOSPHERE_HEIGHT, 256, 128),
      // El brillo del limbo se ve en las caras de atrás de la capa: así sigue ahí con la cámara dentro de ella.
      glow: createGlowMaterial({ color: [0.28, 0.52, 1.0], rim: true, power: 8, intensity: 1.3, side: BackSide }),
    }),
    [],
  )
  useFrame(({ camera }) => {
    if (earth.current) earth.current.visible = !surroundingsFillView(camera)
  })
  return (
    <group ref={earth}>
      <mesh geometry={parts.globe}>
        <meshStandardMaterial map={earthMap} roughness={0.9} metalness={0} />
      </mesh>
      <mesh geometry={parts.iberia}>
        <meshStandardMaterial map={iberiaMap} alphaMap={parts.feather} transparent roughness={0.9} metalness={0} />
      </mesh>
      <mesh geometry={parts.atmosphere} material={parts.glow} />
    </group>
  )
}
