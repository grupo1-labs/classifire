import { useFrame, useLoader, useThree } from '@react-three/fiber'
import { useEffect, useMemo, useRef } from 'react'
import { AdditiveBlending, BufferGeometry, DoubleSide, Float32BufferAttribute, MeshBasicMaterial, type Group, type Vector3 } from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { useSceneValue } from '../deck/sceneValue'
import { satelliteAttitude, satellitePosition, swathPoint } from './orbit'
import { dressSatellite, turnEarthLight } from './satelliteLooks'
import { SWEEP_COLOR } from './sweep'
import { wingAngle } from './wing'

// Sentinel-2C a escala real: el modelo de pitch/scripts/sentinel2.py (Blender), hecho con el plano de Airbus y las
// fotos de ESA. La plataforma y, delante, el MSI, que mira al nadir por una rendija; arriba, el terminal láser
// (LCT), las antenas y los rastreadores de estrellas; los radiadores, hacia el espacio profundo, y el ala de tres
// paneles, hacia el lado del Sol. Ejes locales: X hacia donde vuela, Y a su izquierda y Z al cenit.

/** El GLB, sin Draco (su decodificador se descargaría de internet). También lo usa la portada (`CoverOrbit`). */
export const MODEL = '/models/sentinel2.glb'

/** Cuánto brilla la línea de barrido en el globo (con el bloom, umbral 1) y lo que se ve la franja como mucho. */
const LINE_INTENSITY = 3
const FAN_OPACITY = 0.4

/** Lo que sube la línea sobre el globo: 8 km, por encima del relieve exagerado del entorno, que si no la taparía. */
const LINE_LIFT = 80

/**
 * Lo que ve el MSI: una franja de 290 km perpendicular al vuelo (*push-broom*). Es un abanico que baja
 * del instrumento a la Tierra y, en el suelo, una línea que brilla. Licencia visual: el MSI es pasivo,
 * no emite nada; el abanico y la línea dicen qué mira. La línea mide 2 km de ancho, para que se lea
 * desde 786 km, y va `LINE_LIFT` sobre el globo (desde 786 km no se nota). Sobre el terreno de cerca
 * la pinta el suelo (sweep.ts).
 */
function swathParts(eye: Vector3) {
  const segments = 48
  const sides = Array.from({ length: segments + 1 }, (_, i) => -1 + (2 * i) / segments)
  const fan = new BufferGeometry()
  const positions: number[] = []
  const colors: number[] = []
  // del ojo del MSI (transparente) a la línea del suelo, más intensa abajo
  for (let i = 0; i < segments; i++) {
    for (const [point, alpha] of [
      [eye, 0.12],
      [swathPoint(sides[i]!, LINE_LIFT), 1],
      [swathPoint(sides[i + 1]!, LINE_LIFT), 1],
    ] as const) {
      positions.push(point.x, point.y, point.z)
      colors.push(SWEEP_COLOR.r, SWEEP_COLOR.g, SWEEP_COLOR.b, alpha)
    }
  }
  fan.setAttribute('position', new Float32BufferAttribute(positions, 3))
  fan.setAttribute('color', new Float32BufferAttribute(colors, 4))
  const fanMaterial = new MeshBasicMaterial({
    vertexColors: true,
    transparent: true,
    opacity: FAN_OPACITY,
    blending: AdditiveBlending,
    depthWrite: false,
    side: DoubleSide,
    fog: false,
  })

  const line = new BufferGeometry()
  const strip: number[] = []
  for (const side of sides) {
    for (const along of [-10, 10]) {
      const p = swathPoint(side, LINE_LIFT, along)
      strip.push(p.x, p.y, p.z)
    }
  }
  const index: number[] = []
  for (let i = 0; i < segments; i++) index.push(2 * i, 2 * i + 1, 2 * i + 2, 2 * i + 1, 2 * i + 3, 2 * i + 2)
  line.setAttribute('position', new Float32BufferAttribute(strip, 3))
  line.setIndex(index)
  const lineMaterial = new MeshBasicMaterial({
    color: SWEEP_COLOR.clone().multiplyScalar(LINE_INTENSITY),
    transparent: true,
    depthWrite: false,
    side: DoubleSide,
    fog: false,
  })
  return { fan, fanMaterial, line, lineMaterial }
}

/**
 * Sentinel-2C en su órbita, en el segundo de la pasada que diga la diapositiva (`pass`), con la franja
 * que ve el MSI cuando la diapositiva la enciende (`swath`). El ala gira sobre su eje (el SADM) para
 * mirar al Sol, como en órbita.
 */
export function Sentinel2() {
  const ref = useRef<Group>(null)
  const gl = useThree((s) => s.gl)
  const { scene } = useLoader(GLTFLoader, MODEL)
  const pass = useSceneValue('pass')
  const swathValue = useSceneValue('swath')
  const model = useMemo(() => dressSatellite(scene, gl), [scene, gl])
  const swath = useMemo(() => swathParts(model.eye), [model])
  useEffect(
    () => () => {
      // los materiales y la geometría del GLB los guarda useLoader; lo que se crea aquí, se libera aquí
      model.environment.dispose()
      swath.fan.dispose()
      swath.fanMaterial.dispose()
      swath.line.dispose()
      swath.lineMaterial.dispose()
    },
    [model, swath],
  )
  useFrame(() => {
    const seconds = pass()
    const position = satellitePosition(seconds)
    const attitude = satelliteAttitude(seconds)
    ref.current?.position.copy(position)
    ref.current?.quaternion.copy(attitude)
    turnEarthLight(model, position)
    model.wing.rotation.y = wingAngle(attitude)
    const on = swathValue()
    swath.fanMaterial.opacity = FAN_OPACITY * on
    swath.lineMaterial.opacity = on
    swath.fanMaterial.visible = swath.lineMaterial.visible = on > 0.001
  })
  return (
    <group ref={ref}>
      <primitive object={scene} />
      <mesh geometry={swath.fan} material={swath.fanMaterial} renderOrder={5} />
      <mesh geometry={swath.line} material={swath.lineMaterial} renderOrder={5} />
    </group>
  )
}
