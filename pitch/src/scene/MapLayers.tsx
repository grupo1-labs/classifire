import { Hud } from '@react-three/drei'
import { useThree } from '@react-three/fiber'
import { useEffect } from 'react'
import { AnalysisLayers } from './AnalysisLayers'
import { Comparison } from './Comparison'

/**
 * Nuestras capas de mapa, el análisis y la comparación con Copernicus EMS, encima de la escena ya terminada: después
 * del bloom y del tono AgX, que pinta EffectComposer con prioridad 1. Se mezclan con lo de debajo como en el visor de
 * la app, en sRGB y con su opacidad, así que salen con sus colores y en la transición a la app no cambian. No miran
 * la profundidad: van por encima de todo, humo incluido.
 */
export function MapLayers() {
  return (
    <Hud renderPriority={2}>
      <AnalysisLayers />
      <Comparison />
      <Precompile />
    </Hud>
  )
}

/**
 * Compila los materiales de las capas al cargar, como Preload con la escena, que no los ve: si no, se compilarían al
 * entrar en el análisis o en resultados y el cambio se quedaría pillado. Se compilan antes de que EffectComposer quite
 * el tono del renderer; por eso los materiales van sin tono (`toneMapped: false`): si no, al pintarlos haría falta
 * otro programa.
 */
function Precompile() {
  const { gl, scene, camera } = useThree()
  useEffect(() => void gl.compile(scene, camera), [gl, scene, camera])
  return null
}
