import { useFrame, useLoader, useThree } from '@react-three/fiber'
import { useEffect, useMemo, useRef } from 'react'
import { Float32BufferAttribute, Mesh, MeshBasicMaterial, TorusGeometry, type Group, type Material, type Object3D } from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { useDeck } from '../deck/deck'
import { sceneValue, useSceneValue } from '../deck/sceneValue'
import { EARTH_CENTER, EARTH_RADIUS, ORBIT_ALTITUDE } from './coords'
import {
  COVER_SATELLITE_SCALE,
  coverLineAttitude,
  coverOrbitSeconds,
  coverSatelliteAttitude,
  coverSatellitePosition,
  coverVisibility,
} from './coverOrbit'
import { dressSatellite, turnEarthLight } from './satelliteLooks'
import { MODEL } from './Sentinel2'
import { SWEEP_COLOR } from './sweep'
import { wingAngle } from './wing'

/** El radio del tubo de la línea de la órbita: unos 2 px de grosor a 1920 de ancho cuando pasa por delante del globo. */
const LINE_RADIUS = 90

/** Lo que se ve la órbita entera, muy discreta: lo que más se ve es la estela. */
const LINE_OPACITY = 0.2

/**
 * La estela: lo que brilla de más justo detrás del satélite (con el bloom), lo que se ve como mucho y en cuántos
 * radianes se apaga (unos 90°, lo que se ve de la órbita a 16:9). Dice hacia dónde va, y sigue a la vista un rato
 * después de que el satélite salga.
 */
const TRAIL = { glow: 3, opacity: 0.6, radians: 1.6 }

/** El filo oscuro bajo la línea, como el del perímetro de EMS: sin él, sobre el desierto y las nubes no se ve. */
const EDGE = { radius: 2.5 * LINE_RADIUS, opacity: 0.2 }

/**
 * La línea de la órbita: un anillo fino del color del haz, con su filo oscuro, que la Tierra tapa por detrás. Brilla
 * más justo antes de su ángulo 0, que `coverLineAttitude` pone en el satélite: es la estela, que se apaga a lo largo
 * de la órbita.
 */
function orbitLine() {
  const geometry = new TorusGeometry(EARTH_RADIUS + ORBIT_ALTITUDE, LINE_RADIUS, 6, 512)
  const uv = geometry.getAttribute('uv')
  const colors: number[] = []
  for (let i = 0; i < uv.count; i++) {
    // el anillo va de 0 a 1 en su vuelta (uv.x), y el satélite está en 1, que es también 0
    const trail = Math.exp(-((1 - uv.getX(i)) * 2 * Math.PI) / TRAIL.radians)
    const brightness = 1 + TRAIL.glow * trail
    colors.push(SWEEP_COLOR.r * brightness, SWEEP_COLOR.g * brightness, SWEEP_COLOR.b * brightness, LINE_OPACITY + (TRAIL.opacity - LINE_OPACITY) * trail)
  }
  geometry.setAttribute('color', new Float32BufferAttribute(colors, 4))
  // mezcla normal y no aditiva: sobre el desierto y las nubes, sumar luz la dejaría casi blanca
  const material = new MeshBasicMaterial({ vertexColors: true, transparent: true, depthWrite: false, fog: false })
  const edge = new TorusGeometry(EARTH_RADIUS + ORBIT_ALTITUDE, EDGE.radius, 6, 512)
  const edgeMaterial = new MeshBasicMaterial({ color: 'black', transparent: true, depthWrite: false, fog: false })
  return { geometry, material, edge, edgeMaterial }
}

/**
 * Una copia del satélite con sus propios materiales. El GLB que guarda `useLoader` es el de `Sentinel2`, y un objeto
 * solo cuelga de un sitio; los materiales, porque cada satélite gira su luz con su propia vertical.
 */
function satelliteCopy(scene: Object3D) {
  const object = scene.clone(true)
  const clones = new Map<Material, Material>()
  const clone = (material: Material) => {
    if (!clones.has(material)) clones.set(material, material.clone())
    return clones.get(material)!
  }
  object.traverse((o) => {
    if (o instanceof Mesh) o.material = Array.isArray(o.material) ? o.material.map(clone) : clone(o.material)
  })
  return { object, materials: [...clones.values()] }
}

/**
 * La portada: Sentinel-2 da vueltas a la Tierra, agrandado y acelerado, con la línea de su órbita (ver coverOrbit.ts).
 * Se ve con el valor de escena `orbit`: al salir de la portada se queda quieto y, con la línea, se va en el primer
 * segundo de la bajada al incendio (`coverVisibility`). No toca el satélite de verdad (`Sentinel2`).
 */
export function CoverOrbit() {
  const gl = useThree((s) => s.gl)
  const { scene } = useLoader(GLTFLoader, MODEL)
  const { slide, playhead } = useDeck()
  const orbit = useSceneValue('orbit')
  const satellite = useRef<Group>(null)
  const line = useRef<Group>(null)
  const seconds = useRef(coverOrbitSeconds(0))
  const copy = useMemo(() => satelliteCopy(scene), [scene])
  const model = useMemo(() => dressSatellite(copy.object, gl), [copy, gl])
  const ring = useMemo(orbitLine, [])
  useEffect(
    () => () => {
      // la geometría y las texturas son las del GLB, que guarda useLoader; lo que se crea aquí, se libera aquí
      model.environment.dispose()
      for (const material of copy.materials) material.dispose()
      ring.geometry.dispose()
      ring.material.dispose()
      ring.edge.dispose()
      ring.edgeMaterial.dispose()
    },
    [copy, model, ring],
  )
  useFrame(() => {
    // avanza con el fotograma de la diapositiva que lo enciende; en las demás se queda donde estaba
    if (sceneValue(slide, 'orbit', playhead()) > 0) seconds.current = coverOrbitSeconds(playhead())
    const on = coverVisibility(orbit())
    const visible = on > 0.001
    ring.material.opacity = on
    ring.edgeMaterial.opacity = EDGE.opacity * on
    ring.material.visible = ring.edgeMaterial.visible = visible
    if (satellite.current) satellite.current.visible = visible
    if (!visible || !satellite.current) return
    const position = coverSatellitePosition(seconds.current)
    const attitude = coverSatelliteAttitude(seconds.current)
    satellite.current.position.copy(position)
    satellite.current.quaternion.copy(attitude)
    satellite.current.scale.setScalar(COVER_SATELLITE_SCALE * on)
    line.current?.quaternion.copy(coverLineAttitude(seconds.current))
    turnEarthLight(model, position)
    model.wing.rotation.y = wingAngle(attitude)
  })
  return (
    <>
      <group ref={satellite}>
        <primitive object={copy.object} />
      </group>
      {/* después de las nubes; el filo, antes que la línea */}
      <group ref={line} position={EARTH_CENTER}>
        <mesh geometry={ring.edge} material={ring.edgeMaterial} renderOrder={4} />
        <mesh geometry={ring.geometry} material={ring.material} renderOrder={5} />
      </group>
    </>
  )
}
