import { useFrame, useThree } from '@react-three/fiber'
import { useLayoutEffect, useMemo } from 'react'
import { FogExp2 } from 'three'
import { hazeDensity } from './hazeDensity'

/**
 * La bruma de la atmósfera: cerca del suelo, lo lejano se pierde en ella (y la textura de la NASA,
 * borrosa a esa distancia, no se nota). Desde el espacio no hay. Solo afecta a los materiales
 * estándar; los shaders propios (humo, atmósfera) no la usan.
 */
export function Haze() {
  const scene = useThree((s) => s.scene)
  const fog = useMemo(() => new FogExp2('#aebccb', 0), [])
  // antes de que Preload compile los materiales (también en un efecto de layout, después de este): con la
  // bruma puesta luego, el primer vuelo volvería a compilar los shaders a mitad de camino
  useLayoutEffect(() => {
    scene.fog = fog
    return () => {
      scene.fog = null
    }
  }, [scene, fog])
  useFrame(({ camera }) => {
    fog.density = hazeDensity(camera.position)
  })
  return null
}
