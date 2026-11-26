import { useFrame, useLoader, useThree } from '@react-three/fiber'
import { useEffect, useMemo } from 'react'
import { CanvasTexture, FileLoader, MathUtils, MeshBasicMaterial, SRGBColorSpace } from 'three'
import { useSceneValue } from '../deck/sceneValue'
import { useAnalysis } from './analysisFile'
import { GRID, boxAround, burnedArea, drawComparison, pixelToScene, type EmsPerimeter } from './emsComparison'
import { K } from './coords'
import { curvedPlane } from './ground'
import { useRelief } from './relief'

/**
 * La diapositiva de resultados: nuestra área quemada frente al perímetro de Copernicus EMS del
 * 26 jul, pintados sobre el terreno. Va en `MapLayers`, encima de la escena ya terminada, para que se
 * lea siempre: es una capa de mapa, como las del visor. Se enciende con el valor de escena
 * `comparison` de la diapositiva y se apaga lejos de la escena: si no, al volver del cierre se vería
 * a través de la Tierra.
 */
export function Comparison() {
  const analysis = useAnalysis()
  // el FileLoader es compartido (el relieve lo pone en binario): cada uno fija su tipo de respuesta
  const ems = useLoader(FileLoader, '/ems-26jul.json', (loader) => loader.setResponseType('json')) as unknown as EmsPerimeter
  const heightAt = useRelief()
  const comparison = useSceneValue('comparison')
  const gl = useThree((s) => s.gl)
  const parts = useMemo(() => {
    const box = boxAround(ems.mapped, 24)
    const canvas = document.createElement('canvas')
    canvas.width = box.width
    canvas.height = box.height
    const ctx = canvas.getContext('2d')
    if (!ctx) throw new Error('Sin canvas 2D')
    drawComparison(ctx, box, burnedArea(analysis), ems)
    const map = new CanvasTexture(canvas)
    map.colorSpace = SRGBColorSpace
    map.anisotropy = 8
    const center = pixelToScene(box.left + box.width / 2, box.top + box.height / 2)
    // por encima del suelo de la escena (lift 1,5), con vértices cada 300 m como él
    const geometry = curvedPlane(box.width * GRID.pixel * K, box.height * GRID.pixel * K, center.x, center.y, 2, 3, heightAt)
    // sin tono (toneMapped), como todo lo de `MapLayers`
    const material = new MeshBasicMaterial({ map, transparent: true, depthTest: false, depthWrite: false, fog: false, toneMapped: false })
    return { geometry, material, map }
  }, [analysis, ems, heightAt])
  // el lienzo se sube al cargar: si no, se sube al entrar en resultados y el cambio se queda pillado
  useEffect(() => gl.initTexture(parts.map), [parts, gl])
  useEffect(
    () => () => {
      parts.geometry.dispose()
      parts.material.dispose()
      parts.map.dispose()
    },
    [parts],
  )
  useFrame(({ camera }) => {
    // del todo a menos de 200 km del centro de la escena y nada a más de 400 km
    const opacity = comparison() * (1 - MathUtils.smoothstep(camera.position.length(), 2000, 4000))
    parts.material.opacity = opacity
    parts.material.visible = opacity > 0.001
  })
  return <mesh geometry={parts.geometry} material={parts.material} renderOrder={4} />
}
