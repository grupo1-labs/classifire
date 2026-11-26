import { useTexture } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { useMemo, useRef } from 'react'
import { MathUtils, ShaderMaterial, Vector3, type Group } from 'three'
import { useDeck } from '../deck/deck'
import { EARTH_CENTER, EARTH_RADIUS, POLE, SUN_DIRECTION } from './coords'
import { surroundingsFillView } from './cover'
import { cloudDrift, sphere, type Area } from './globe'

/** El recorte de las nubes de la NASA a 8K que se ve desde la portada (pitch/scripts/nubes.py). */
const CLOUDS_AREA: Area = { west: -95, east: 65, south: -40, north: 85 }

/**
 * Las nubes de la NASA (un día cualquiera), 4 km por encima del suelo. El 26 jul la Península estaba
 * despejada: no hay nubes en los 7–13° alrededor de la escena (como en construir.py). Los bordes del
 * recorte se funden. Cuando el entorno Sentinel-2 llena el encuadre no se pintan: todo lo que se ve
 * está a menos de 2° de la escena, donde no hay ninguna.
 */
export function Clouds() {
  const { time } = useDeck()
  const layer = useRef<Group>(null)
  const map = useTexture('/textures/nubes-8k.jpg')
  const parts = useMemo(() => {
    const material = new ShaderMaterial({
      uniforms: {
        uMap: { value: map },
        uSun: { value: SUN_DIRECTION },
        uEarthCenter: { value: EARTH_CENTER },
        uUp: { value: new Vector3(0, 0, 1) },
        uClear: { value: [Math.cos(MathUtils.degToRad(13)), Math.cos(MathUtils.degToRad(7))] },
      },
      vertexShader: /* glsl */ `
        #include <common>
        #include <logdepthbuf_pars_vertex>
        uniform vec3 uEarthCenter;
        varying vec2 vUv;
        varying vec3 vNormal;
        void main() {
          vUv = uv;
          vec4 world = modelMatrix * vec4(position, 1.0);
          vNormal = normalize(world.xyz - uEarthCenter);
          gl_Position = projectionMatrix * viewMatrix * world;
          #include <logdepthbuf_vertex>
        }
      `,
      fragmentShader: /* glsl */ `
        #include <common>
        #include <logdepthbuf_pars_fragment>
        uniform sampler2D uMap;
        uniform vec3 uSun;
        uniform vec3 uUp;
        uniform vec2 uClear;
        varying vec2 vUv;
        varying vec3 vNormal;
        void main() {
          #include <logdepthbuf_fragment>
          float cloud = pow(texture2D(uMap, vUv).r, 1.3);
          float clear = 1.0 - smoothstep(uClear.x, uClear.y, dot(vNormal, uUp));
          vec2 edge = min(vUv, 1.0 - vUv);
          float inside = smoothstep(0.0, 0.05, min(edge.x, edge.y));
          float light = 0.05 + 0.95 * max(dot(vNormal, uSun), 0.0);
          gl_FragColor = vec4(vec3(light), cloud * clear * inside);
        }
      `,
      transparent: true,
      depthWrite: false,
    })
    return { geometry: sphere(EARTH_RADIUS + 40, 384, 300, CLOUDS_AREA), material }
  }, [map])
  useFrame(({ camera }) => {
    if (!layer.current) return
    layer.current.quaternion.setFromAxisAngle(POLE, cloudDrift(time()))
    layer.current.visible = !surroundingsFillView(camera)
  })
  // La capa gira alrededor del centro de la Tierra: el grupo está en el centro y la malla, devuelta a su sitio.
  return (
    <group ref={layer} position={EARTH_CENTER}>
      <mesh geometry={parts.geometry} material={parts.material} position={EARTH_CENTER.clone().negate()} />
    </group>
  )
}
