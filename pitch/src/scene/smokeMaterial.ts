import { Color, FrontSide, ShaderMaterial } from 'three'
import { WIND } from './coords'
import { valueNoiseTexture, worleyTexture } from './noise3d'
import { PLUME_GLSL, plumeUniforms, type PlumeTextures } from './plume'
import { SWEEP_GLSL, type SweepUniforms } from './sweep'

/**
 * La luz del Sol en el humo. Con ella, el humo denso visto desde arriba sale con el brillo que tiene en
 * la imagen (una reflectancia aparente de ~0,43, como el suelo de 0,43 bajo el mismo Sol).
 */
const SUN_SMOKE = 0.95

/**
 * Cómo se mueve el humo: avanza con el viento y sube (unidades de la escena por segundo, cada una
 * 100 m/s), y su deformación cambia (celdas del ruido por segundo), así que los bultos hierven. Va
 * acelerado, como un timelapse: a 92 km, a su velocidad real no se vería moverse. Es la misma en todas
 * partes: si cambiara de un sitio a otro, el ruido se estiraría más cuanto más tiempo lleva abierta la
 * página (el reloj de ambiente no se reinicia), y a los 10 min saldría en rayas.
 */
const SMOKE_MOTION = { wind: 1.8, rise: 0.9, boil: 0.045 }

/**
 * El humo, por *raymarching* sobre el penacho de `plumeAt` (plume.ts). Lo que lo hace humo y no nube:
 * - **la forma**: sale del suelo como una cortina sobre el frente, sube con la distancia y se abre en
 *   un penacho; cerca del fuego, los bordes se rompen en bultos de convección (ruido celular), y lejos
 *   se estiran a favor del viento en un velo con estrías;
 * - **la luz**: el humo absorbe (hollín), así que lo que no ve el Sol queda gris pardo y oscuro. Cada
 *   muestra mira cuánto humo tiene hacia el Sol, con el detalle en el primer paso: así cada bulto tiene
 *   su cara iluminada y su sombra. Más un poco de luz que se cuela y la del cielo, más en el techo;
 * - **el color**: blanquecino donde sale y gris pardo después; azulado donde es fino.
 * Todo avanza con el viento, sube y hierve (`SMOKE_MOTION`). Se pinta en las caras delanteras de la
 * caja (la cámara va por encima) y cada rayo se para en el suelo. Lleva los `#include <logdepthbuf_*>`
 * del Canvas (ver glowMaterial.ts). Lo que ya ha visto la línea de barrido (`sweep`) no tiene humo: el
 * SWIR lo atraviesa. Y desde la clave no queda nada (`uSmokeLeft`).
 */
export function createSmokeMaterial(textures: PlumeTextures, sweep: SweepUniforms) {
  const uniforms: Record<string, { value: unknown }> = {
    ...plumeUniforms(textures),
    ...sweep,
    uNoise: { value: valueNoiseTexture() },
    uWorley: { value: worleyTexture() },
    uWind: { value: [WIND.x, WIND.y] },
    uTime: { value: 0 },
    uMotion: { value: [SMOKE_MOTION.wind, SMOKE_MOTION.rise, SMOKE_MOTION.boil] },
    uSunColor: { value: new Color(1.0, 0.95, 0.86).multiplyScalar(SUN_SMOKE) },
    uSkyColor: { value: new Color(0.52, 0.62, 0.8).multiplyScalar(0.16) },
    // gris pardo el humo hecho, crema el que acaba de salir (lleva vapor) y algo azulado el velo fino
    uAlbedoDense: { value: new Color(0.56, 0.5, 0.43) },
    uAlbedoFresh: { value: new Color(0.9, 0.85, 0.76) },
    uAlbedoThin: { value: new Color(0.62, 0.65, 0.72) },
  }
  return new ShaderMaterial({
    uniforms,
    vertexShader: /* glsl */ `
      #include <common>
      #include <logdepthbuf_pars_vertex>
      varying vec3 vWorld;
      void main() {
        vec4 world = modelMatrix * vec4(position, 1.0);
        vWorld = world.xyz;
        gl_Position = projectionMatrix * viewMatrix * world;
        #include <logdepthbuf_vertex>
      }
    `,
    fragmentShader: /* glsl */ `
      #include <common>
      #include <logdepthbuf_pars_fragment>
      precision highp sampler3D;
      ${PLUME_GLSL}
      ${SWEEP_GLSL}
      uniform sampler3D uNoise;
      uniform sampler3D uWorley;
      uniform vec2 uWind;
      uniform float uTime;
      uniform vec3 uMotion;  // viento y subida (unidades/s), lo que hierve (celdas del ruido/s)
      uniform vec3 uSunColor;
      uniform vec3 uSkyColor;
      uniform vec3 uAlbedoDense;
      uniform vec3 uAlbedoFresh;
      uniform vec3 uAlbedoThin;
      varying vec3 vWorld;

      // ruido de valor suave con una sola lectura: se redondea la coordenada como hace smoothstep
      float valueNoise(vec3 p) {
        vec3 i = floor(p);
        vec3 f = fract(p);
        f = f * f * (3.0 - 2.0 * f);
        return texture(uNoise, (i + f + 0.5) / 32.0).r;
      }

      float hash(vec2 p) {
        return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453);
      }

      // Henyey-Greenstein
      float phaseHG(float c, float g) {
        float g2 = g * g;
        return (1.0 - g2) / (4.0 * PI * pow(1.0 + g2 - 2.0 * g * c, 1.5));
      }

      // la densidad con detalle (0–1, relativa a plume.magnitude)
      float smokeDetail(vec3 p, Plume plume) {
        // el humo avanza con el viento y sube, igual en todas partes (ver SMOKE_MOTION)
        vec3 q = p - vec3(uWind * uMotion.x, uMotion.y) * uTime;
        // deformar el espacio da remolinos; y, como la deformación cambia con el tiempo, los bultos hierven
        vec3 eddies = q * 0.03 + vec3(0.0, 0.0, uMotion.z * uTime);
        vec3 warp = vec3(valueNoise(eddies), valueNoise(eddies + 31.7), valueNoise(eddies + 57.3)) - 0.5;
        q += warp * 24.0;
        // el detalle, algo estirado a favor del viento (siempre igual: si el estirado cambiara de un sitio a
        // otro, el ruido se doblaría en arcos)
        vec2 across = vec2(-uWind.y, uWind.x);
        vec3 qs = vec3(uWind * dot(q.xy, uWind) / 1.7 + across * dot(q.xy, across), q.z);
        // bultos de unos 4 km: a 90 km de distancia, más pequeños no se leen
        vec4 w = texture(uWorley, qs / 160.0);
        float billows = w.r * 0.6 + w.g * 0.28 + w.b * 0.12;
        // cerca del fuego, bordes en bultos; lejos, un velo apenas roto. Pegado al suelo sobre el frente no
        // se rompe: es el muro de humo que sale de la línea de llamas
        float erode = mix(0.35, 0.78, plume.fresh) * mix(smoothstep(1.0, 6.0, plume.height), 1.0, 1.0 - plume.fresh);
        float shaped = clamp((plume.shape - (1.0 - billows) * erode) / max(1.0 - (1.0 - billows) * erode, 0.05), 0.0, 1.0);
        // detalle fino en los bordes
        float fine = texture(uWorley, qs / 32.0).g;
        shaped = clamp(shaped - (1.0 - fine) * 0.3 * (1.0 - shaped), 0.0, 1.0);
        // y bultos también por dentro: con la sombra hacia el Sol, cada uno tiene su cara clara y su sombra
        return shaped * mix(0.15, 1.7, billows * billows);
      }

      void main() {
        #include <logdepthbuf_fragment>
        vec3 origin = cameraPosition;
        vec3 dir = normalize(vWorld - origin);
        vec3 t0 = (uPlumeBoxMin - origin) / dir;
        vec3 t1 = (uPlumeBoxMax - origin) / dir;
        vec3 tMin = min(t0, t1);
        vec3 tMax = max(t0, t1);
        float near = max(max(max(tMin.x, tMin.y), tMin.z), 0.0);
        float far = min(min(tMax.x, tMax.y), tMax.z);
        if (far <= near) discard;
        // Si el rayo entra y sale de la caja por lo que la línea de barrido ya ha dejado atrás del todo, todo el rayo va
        // por ahí (fullyScanned, en SWEEP_GLSL), y ahí no queda humo que pintar cuando lo ya visto se ve del todo (la
        // clave): sin recorrerlo paso a paso
        vec2 entry = (origin + dir * near).xy;
        vec2 exit = (origin + dir * far).xy;
        if ((1.0 - uScan.w) * uSmokeLeft < 0.01 && fullyScanned(entry) && fullyScanned(exit)) discard;

        // la mayor parte de la luz sale hacia delante; el resto, por igual
        float phase = mix(1.0, 4.0 * PI * phaseHG(dot(dir, uSunDir), 0.55), 0.4);
        vec3 color = vec3(0.0);
        float transmittance = 1.0;
        float t = near + 2.5 * hash(gl_FragCoord.xy);
        for (int i = 0; i < 260; i++) {
          if (t >= far || transmittance < 0.02) break;
          vec3 p = origin + dir * t;
          Plume plume = plumeAt(p);
          float keep = (1.0 - scanned(p.xy)) * uSmokeLeft;
          // fuera del penacho, o donde ya ha pasado la línea de barrido, pasos largos
          if (plume.shape < 0.01 || keep < 0.01) {
            t += 5.0;
            continue;
          }
          float dt = 2.5;
          float shaped = smokeDetail(p, plume);
          float sigma = plume.magnitude * shaped * uSmokeSigma * keep;
          if (sigma > 1e-4) {
            // el humo que hay hacia el Sol: los tres primeros pasos (hasta unos 1,8 km) con el detalle, que es
            // lo que da a cada bulto su cara iluminada y su sombra; el resto, con la forma
            float depth = 0.0;
            float stepLength = 2.5;
            vec3 q = p;
            for (int k = 0; k < 5; k++) {
              q += uSunDir * stepLength;
              Plume light = plumeAt(q);
              depth += light.magnitude * (k < 3 ? smokeDetail(q, light) : light.shape) * stepLength * (1.0 - scanned(q.xy)) * uSmokeLeft;
              stepLength *= 2.0;
            }
            float sun = exp(-depth * uSmokeSigma);
            vec3 albedo = mix(uAlbedoDense, uAlbedoFresh, plume.fresh);
            albedo = mix(uAlbedoThin, albedo, smoothstep(0.05, 0.5, shaped));
            vec3 light = uSunColor * (sun * phase + 0.07 * pow(sun, 0.25)) + uSkyColor * mix(0.2, 1.0, plume.rel);
            float alpha = 1.0 - exp(-sigma * dt);
            color += transmittance * alpha * albedo * light;
            transmittance *= 1.0 - alpha;
          }
          t += dt;
        }
        gl_FragColor = vec4(color, 1.0 - transmittance);
      }
    `,
    side: FrontSide,
    transparent: true,
    premultipliedAlpha: true,
    depthWrite: false,
  })
}
