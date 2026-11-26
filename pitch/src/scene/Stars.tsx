import { useTexture } from '@react-three/drei'
import { useFrame, useLoader, useThree } from '@react-three/fiber'
import { useMemo } from 'react'
import {
  AdditiveBlending,
  BackSide,
  BufferAttribute,
  BufferGeometry,
  CanvasTexture,
  FileLoader,
  LinearFilter,
  MathUtils,
  ShaderMaterial,
  SphereGeometry,
  SRGBColorSpace,
  Vector3,
} from 'three'
import { PASS_TIME, altitude } from './coords'
import { celestialToSceneMatrix, sceneToCelestial, starColor } from './sky'

/** Las estrellas y el cielo solo se ven desde el espacio. Con 0 no se pintan: aportarían negro. */
const skyFade = (cameraAltitude: number) => MathUtils.smoothstep(cameraAltitude, 3000, 9000)

/**
 * El brillo difuso de la Vía Láctea: el mapa de la NASA (Deep Star Maps 2020, ver
 * pitch/scripts/cielo.py) desenfocado, para que sus estrellas, ampliadas, no se vean como manchas:
 * las estrellas son los puntos de `Stars`. Orientado para el instante de la pasada y en el infinito:
 * la cámara lo gira pero no lo desplaza.
 */
export function SkyMap() {
  const source = useTexture('/textures/cielo-4k.jpg')
  const parts = useMemo(() => {
    const image = source.image as CanvasImageSource & { width: number; height: number }
    const canvas = document.createElement('canvas')
    canvas.width = image.width
    canvas.height = image.height
    const ctx = canvas.getContext('2d')
    if (!ctx) throw new Error('Sin canvas 2D')
    ctx.filter = 'blur(6px)'
    ctx.drawImage(image, 0, 0)
    const map = new CanvasTexture(canvas)
    map.colorSpace = SRGBColorSpace
    // sin mipmaps: en la costura de la ascensión recta (12 h) el salto de coordenadas dejaría una línea
    map.generateMipmaps = false
    map.minFilter = LinearFilter
    const material = new ShaderMaterial({
      uniforms: { uMap: { value: map }, uSceneToSky: { value: sceneToCelestial(PASS_TIME) }, uFade: { value: 1 } },
      vertexShader: /* glsl */ `
        #include <common>
        #include <logdepthbuf_pars_vertex>
        varying vec3 vDirection;
        void main() {
          vDirection = position;
          gl_Position = projectionMatrix * vec4(mat3(viewMatrix) * position * 1.5e6, 1.0);
          #include <logdepthbuf_vertex>
        }
      `,
      fragmentShader: /* glsl */ `
        #include <common>
        #include <logdepthbuf_pars_fragment>
        uniform sampler2D uMap;
        uniform mat3 uSceneToSky;
        uniform float uFade;
        varying vec3 vDirection;
        void main() {
          #include <logdepthbuf_fragment>
          vec3 d = normalize(uSceneToSky * normalize(vDirection));
          // equirrectangular: 0 h en el centro, la ascensión recta crece hacia la izquierda y el norte arriba
          vec2 uv = vec2(0.5 - atan(d.y, d.x) / (2.0 * PI), 0.5 + asin(clamp(d.z, -1.0, 1.0)) / PI);
          // casi sin color: desenfocado, el polvo cálido del núcleo galáctico parece una mancha
          vec3 glow = texture2D(uMap, uv).rgb;
          glow = mix(vec3(dot(glow, vec3(0.2126, 0.7152, 0.0722))), glow, 0.25);
          gl_FragColor = vec4(glow * 0.4 * uFade, 1.0);
        }
      `,
      side: BackSide,
      depthWrite: false,
    })
    return { geometry: new SphereGeometry(1, 64, 32), material }
  }, [source])
  useFrame(({ camera }) => {
    const fade = skyFade(altitude(camera.position))
    parts.material.uniforms.uFade!.value = fade
    parts.material.visible = fade > 0
  })
  return <mesh geometry={parts.geometry} material={parts.material} frustumCulled={false} renderOrder={-2} />
}

/**
 * Cuánto brillan. El brillo va con el flujo elevado a 0,35 (no a 1): como en una foto de larga
 * exposición, las de magnitud 6 se ven como puntos finos y Sirio pasa del umbral del bloom.
 */
const EXPOSURE = 2.2

/**
 * Las ~118 000 estrellas del catálogo Hipparcos (`public/stars.bin`, ver pitch/scripts/estrellas.py),
 * donde estaban en la pasada (26 jul, 11:20 UTC), con su brillo y su color. Son puntos, así que se
 * ven nítidas a cualquier resolución. Están en el infinito: giran con la cámara pero no se desplazan
 * con ella. Solo se ven desde el espacio. Licencia: con la Tierra iluminada, una foto real no las sacaría.
 */
export function Stars() {
  const gl = useThree((s) => s.gl)
  const catalog = useLoader(FileLoader, '/stars.bin', (loader) => loader.setResponseType('arraybuffer')) as ArrayBuffer
  const parts = useMemo(() => {
    const view = new DataView(catalog)
    const count = catalog.byteLength / 6
    const toScene = celestialToSceneMatrix(PASS_TIME)
    const direction = new Float32Array(3 * count)
    const color = new Float32Array(3 * count)
    const intensity = new Float32Array(count)
    const size = new Float32Array(count)
    const d = new Vector3()
    for (let i = 0; i < count; i++) {
      // 6 bytes por estrella: AR (uint16), Dec (int16), V (uint8) y B−V (uint8)
      const ra = MathUtils.degToRad((view.getUint16(6 * i, true) / 65535) * 360)
      const dec = MathUtils.degToRad((view.getInt16(6 * i + 2, true) / 32767) * 90)
      const magnitude = view.getUint8(6 * i + 4) / 20 - 2
      const bv = view.getUint8(6 * i + 5) / 80 - 0.5
      d.set(Math.cos(dec) * Math.cos(ra), Math.cos(dec) * Math.sin(ra), Math.sin(dec)).applyMatrix3(toScene)
      direction.set([d.x, d.y, d.z], 3 * i)
      const c = starColor(bv)
      color.set([c.r, c.g, c.b], 3 * i)
      const flux = 10 ** (-0.4 * magnitude)
      intensity[i] = EXPOSURE * flux ** 0.35
      size[i] = 1.4 + 2.8 * Math.min(1, flux ** 0.3)
    }
    const geometry = new BufferGeometry()
    geometry.setAttribute('position', new BufferAttribute(direction, 3))
    geometry.setAttribute('color', new BufferAttribute(color, 3))
    geometry.setAttribute('intensity', new BufferAttribute(intensity, 1))
    geometry.setAttribute('size', new BufferAttribute(size, 1))
    const material = new ShaderMaterial({
      uniforms: { uFade: { value: 1 }, uPixelRatio: { value: 1 } },
      vertexShader: /* glsl */ `
        #include <common>
        #include <logdepthbuf_pars_vertex>
        attribute vec3 color;
        attribute float intensity;
        attribute float size;
        uniform float uFade;
        uniform float uPixelRatio;
        varying vec3 vColor;
        void main() {
          // solo la rotación de la cámara: la estrella queda a la misma distancia se mueva como se mueva
          vec3 view = mat3(viewMatrix) * position;
          gl_Position = projectionMatrix * vec4(view * 1.0e6, 1.0);
          gl_PointSize = size * uPixelRatio;
          vColor = color * intensity * uFade;
          #include <logdepthbuf_vertex>
        }
      `,
      fragmentShader: /* glsl */ `
        #include <common>
        #include <logdepthbuf_pars_fragment>
        varying vec3 vColor;
        void main() {
          #include <logdepthbuf_fragment>
          vec2 c = gl_PointCoord - 0.5;
          gl_FragColor = vec4(vColor * exp(-16.0 * dot(c, c)), 1.0);
        }
      `,
      transparent: true,
      depthWrite: false,
      blending: AdditiveBlending,
    })
    return { geometry, material }
  }, [catalog])
  useFrame(({ camera }) => {
    const fade = skyFade(altitude(camera.position))
    parts.material.uniforms.uFade!.value = fade
    parts.material.uniforms.uPixelRatio!.value = gl.getPixelRatio()
    parts.material.visible = fade > 0
  })
  return <points geometry={parts.geometry} material={parts.material} frustumCulled={false} renderOrder={-1} />
}
