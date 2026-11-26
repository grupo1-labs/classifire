import { OrbitControls } from '@react-three/drei'
import { useFrame, useThree } from '@react-three/fiber'
import { useEffect, useRef } from 'react'
import { Matrix4, Quaternion, Vector3, type PerspectiveCamera } from 'three'
import { DEFAULT_BLEND, useDeck } from './deck'
import { MIDDLE, applyCenter, framingAt, lensToFov, toVector, upFor } from './framing'
import { slideBlendProgress } from './timeline'

/** Por dónde va la cámara entre dos posiciones a medida que `k` va de 0 a 1. */
export type CameraPath = (from: Vector3, to: Vector3, k: number) => Vector3

interface Pose {
  position: Vector3
  quaternion: Quaternion
  lens: number
  center: readonly [number, number]
}

const straight: CameraPath = (from, to, k) => from.clone().lerp(to, k)

/** La orientación de una cámara en `position` que mira a `target`, con `up` arriba (o lo de `upFor`). */
function orientation(position: Vector3, target: Vector3, up = upFor(position, target)): Quaternion {
  return new Quaternion().setFromRotationMatrix(new Matrix4().lookAt(position, target, up))
}

/**
 * Lleva la cámara al encuadre de la diapositiva. Al cambiar de diapositiva (o al salir del modo
 * libre) parte de donde estaba y llega en `blend` segundos: la posición sigue `path` y la orientación
 * gira con slerp repartida por todo el viaje, sin giros bruscos al final. Después sigue el encuadre.
 */
export function CameraRig({ path = straight }: { path?: CameraPath }) {
  const { slide, entry, playhead, time, frozen, free } = useDeck()
  const camera = useThree((s) => s.camera) as PerspectiveCamera
  // Las OrbitControls de drei se registran aquí con makeDefault; solo hace falta su target.
  const controls = useThree((s) => s.controls) as unknown as { target: Vector3 } | null
  const lens = useRef(35)
  const center = useRef<readonly [number, number]>(MIDDLE)
  const target = useRef(new Vector3())
  const blend = useRef<{ from: Pose; start: number } | null>(null)

  useEffect(() => {
    blend.current = {
      from: { position: camera.position.clone(), quaternion: camera.quaternion.clone(), lens: lens.current, center: center.current },
      start: performance.now(),
    }
  }, [entry, free, camera])

  // P copia el encuadre que se ve, listo para pegarlo en slides.tsx.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'p' || e.ctrlKey || e.metaKey || e.altKey) return
      const round = (v: Vector3) => v.toArray().map((n) => Math.round(n * 10) / 10)
      const text = `framing: { position: [${round(camera.position).join(', ')}], target: [${round(target.current).join(', ')}], lens: ${Math.round(lens.current)} },`
      console.info(text)
      navigator.clipboard?.writeText(text).catch(() => {})
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [camera])

  useFrame(({ size }) => {
    if (free) {
      // Las OrbitControls mueven la cámara; aquí solo se apunta a qué mira.
      if (controls) target.current.copy(controls.target)
      return
    }
    const framing = framingAt(slide.framing, playhead(), time())
    const goal = toVector(framing.position)
    const look = toVector(framing.target)
    let position = goal
    let quaternion = orientation(goal, look, framing.up && toVector(framing.up))
    let currentLens = framing.lens
    const goalCenter = framing.center ?? MIDDLE
    let currentCenter = goalCenter
    const b = blend.current
    if (b && !frozen) {
      const k = slideBlendProgress(slide, (performance.now() - b.start) / 1000, DEFAULT_BLEND)
      if (k < 1) {
        position = path(b.from.position, goal, k)
        quaternion = b.from.quaternion.clone().slerp(quaternion, k)
        currentLens = b.from.lens + (framing.lens - b.from.lens) * k
        currentCenter = [0, 1].map((i) => b.from.center[i]! + (goalCenter[i]! - b.from.center[i]!) * k) as [number, number]
      } else {
        blend.current = null
      }
    } else if (frozen) {
      blend.current = null
    }
    camera.position.copy(position)
    camera.quaternion.copy(quaternion)
    lens.current = currentLens
    target.current.copy(position).addScaledVector(new Vector3(0, 0, -1).applyQuaternion(quaternion), goal.distanceTo(look))
    const fov = lensToFov(currentLens, size.width / size.height)
    if (camera.fov !== fov) {
      camera.fov = fov
      camera.updateProjectionMatrix()
    }
    if (currentCenter[0] !== center.current[0] || currentCenter[1] !== center.current[1]) {
      applyCenter(camera, currentCenter)
      center.current = currentCenter
    }
  })

  return free ? <OrbitControls makeDefault target={target.current.toArray()} /> : null
}
