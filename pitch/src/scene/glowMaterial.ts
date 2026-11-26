import { AdditiveBlending, Color, FrontSide, ShaderMaterial, type Side } from 'three'

interface GlowOptions {
  color: [number, number, number]
  /** true: brilla en el borde (la atmósfera). false: en el centro (el haz). */
  rim: boolean
  power: number
  intensity?: number
  /** Ondas que recorren la malla a lo largo de su `uv.y`; 0 = sin ondas. */
  pulse?: number
  side?: Side
}

/**
 * Brillo aditivo según el ángulo con la vista: el "Layer Weight → Facing" de los materiales de
 * construir.py. Sirve de plantilla para shaders propios: con la profundidad logarítmica del
 * Canvas, el shader tiene que llevar los cuatro `#include <logdepthbuf_*>` o se pinta mal.
 */
export function createGlowMaterial({ color, rim, power, intensity = 1, pulse = 0, side = FrontSide }: GlowOptions) {
  return new ShaderMaterial({
    uniforms: {
      uColor: { value: new Color(...color) },
      uRim: { value: rim ? 1 : 0 },
      uPower: { value: power },
      uIntensity: { value: intensity },
      uPulse: { value: pulse },
      uTime: { value: 0 },
    },
    vertexShader: /* glsl */ `
      #include <common>
      #include <logdepthbuf_pars_vertex>
      varying vec3 vNormal;
      varying vec3 vView;
      varying vec2 vUv;
      void main() {
        vec4 mvPosition = modelViewMatrix * vec4(position, 1.0);
        vNormal = normalize(normalMatrix * normal);
        vView = normalize(-mvPosition.xyz);
        vUv = uv;
        gl_Position = projectionMatrix * mvPosition;
        #include <logdepthbuf_vertex>
      }
    `,
    fragmentShader: /* glsl */ `
      #include <common>
      #include <logdepthbuf_pars_fragment>
      uniform vec3 uColor;
      uniform float uRim;
      uniform float uPower;
      uniform float uIntensity;
      uniform float uPulse;
      uniform float uTime;
      varying vec3 vNormal;
      varying vec3 vView;
      varying vec2 vUv;
      void main() {
        #include <logdepthbuf_fragment>
        float facing = abs(dot(normalize(vNormal), normalize(vView)));
        float glow = pow(mix(facing, 1.0 - facing, uRim), uPower);
        float wave = 1.0 - uPulse + uPulse * sin(vUv.y * 60.0 - uTime);
        gl_FragColor = vec4(uColor * glow * wave * uIntensity, 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }
    `,
    side,
    transparent: true,
    depthWrite: false,
    blending: AdditiveBlending,
  })
}
