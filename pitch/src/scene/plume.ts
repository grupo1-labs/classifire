import { Vector3, Vector4, type Texture } from 'three'
import { SUN_DIRECTION } from './coords'
import { PLUME, SMOKE_BOX, SMOKE_EXAGGERATION } from './smokeVolume'

/** Cuánto apaga la luz el humo de densidad 1 por unidad de recorrido en la escena. */
export const SMOKE_SIGMA = 0.42

/** Las texturas del penacho (ver smokeField.ts). */
export interface PlumeTextures {
  /** R: cuánto humo llega; G: distancia viento abajo a su fuego (unidades); B: intensidad de ese fuego; A: libre. */
  plume: Texture
  /** La altura del suelo, de 0 a `groundRange`. */
  ground: Texture
  groundRange: number
  /** La opacidad del humo de la imagen (humo-26jul-alfa.jpg): hasta dónde llega la cola lejana. */
  imageSmoke: Texture
}

/** Los uniforms del penacho, los mismos para el humo y para su sombra en el suelo. */
export function plumeUniforms(textures: PlumeTextures) {
  return {
    uPlume: { value: textures.plume },
    uPlumeGround: { value: textures.ground },
    uPlumeGroundRange: { value: textures.groundRange },
    uImageSmoke: { value: textures.imageSmoke },
    uPlumeBoxMin: { value: SMOKE_BOX.min },
    uPlumeBoxMax: { value: SMOKE_BOX.max },
    uExaggeration: { value: SMOKE_EXAGGERATION },
    uRise: { value: new Vector4(PLUME.heightWeak, PLUME.heightStrong, PLUME.riseLength, PLUME.radius0) },
    uSpread: { value: new Vector3(PLUME.radiusPerRise, PLUME.radiusPerDistance, PLUME.dilution) },
    uPlumeLength: { value: PLUME.length },
    uSmokeSigma: { value: SMOKE_SIGMA },
    uSunDir: { value: SUN_DIRECTION },
  }
}

/**
 * La forma del penacho sin detalle, en GLSL: la usan el humo (con los bultos encima) y el suelo (para
 * la sombra). `plumeAt` da, en un punto de la escena:
 * - `magnitude`: la densidad en el eje del penacho a esa distancia del fuego. Se apaga con la
 *   distancia, se diluye al engordar y sigue al humo de la imagen (del todo en la cola lejana);
 * - `shape` (0–1): dónde está el punto dentro del penacho: 1 en el eje y 0 fuera. En altura es una
 *   campana alrededor de una línea que sube con la distancia (de la cortina sobre el frente a la
 *   altura final) y, de lado, lo que se abre el cono;
 * - `rel` (0–1): de la base al techo del penacho; `fresh` (0–1): lo cerca que está del fuego; y
 *   `height`: la altura real sobre el suelo, en 100 m.
 */
export const PLUME_GLSL = /* glsl */ `
  uniform sampler2D uPlume;
  uniform sampler2D uPlumeGround;
  uniform float uPlumeGroundRange;
  uniform sampler2D uImageSmoke;
  uniform vec3 uPlumeBoxMin;
  uniform vec3 uPlumeBoxMax;
  uniform float uExaggeration;
  uniform vec4 uRise;    // altura final (débil, fuerte), longitud de subida, radio en el frente (100 m reales)
  uniform vec3 uSpread;  // radio por altura subida, radio por distancia, dilución
  uniform float uPlumeLength;
  uniform float uSmokeSigma;
  uniform vec3 uSunDir;

  struct Plume {
    float magnitude;
    float shape;
    float rel;
    float fresh;
    float height;
  };

  Plume plumeAt(vec3 p) {
    Plume plume = Plume(0.0, 0.0, 0.0, 0.0, 0.0);
    vec2 uv = (p.xy - uPlumeBoxMin.xy) / (uPlumeBoxMax.xy - uPlumeBoxMin.xy);
    if (uv.x <= 0.0 || uv.y <= 0.0 || uv.x >= 1.0 || uv.y >= 1.0) return plume;
    vec4 field = texture(uPlume, uv);
    if (field.r < 0.002) return plume;
    float ground = texture(uPlumeGround, uv).r * uPlumeGroundRange;
    // la altura real sobre el suelo, en 100 m
    float h = (p.z - ground) / uExaggeration;
    if (h <= 0.0) return plume;
    float s = field.g;
    float decay = exp(-s / uPlumeLength);
    float centre = mix(uRise.x, uRise.y, field.b) * (1.0 - exp(-s / uRise.z));
    float radius = uRise.w + uSpread.x * centre + uSpread.y * s;
    float x = (h - centre) / radius;
    if (abs(x) > 2.2) return plume;
    // de lado: lo que queda de la fuerza al quitarle lo que se ha apagado con la distancia
    float lateral = clamp(field.r / decay, 0.0, 1.0);
    // la densidad sigue al humo de la imagen, muy suavizado (unos 2 km): cerca del fuego, un poco
    // (es más denso donde la imagen lo es); en la cola lejana, del todo (hasta dónde llega)
    float image = textureLod(uImageSmoke, uv, 5.0).r;
    float tail = mix(mix(0.6, 1.5, image), clamp(image * 2.2, 0.08, 1.4), smoothstep(40.0, 220.0, s));
    plume.magnitude = decay * pow(uRise.w / radius, uSpread.z) * tail;
    plume.shape = lateral * exp(-1.6 * x * x);
    plume.rel = clamp(0.5 + 0.5 * x, 0.0, 1.0);
    plume.fresh = exp(-s / 50.0);
    plume.height = h;
    return plume;
  }

  // la profundidad óptica del penacho, sin detalle, desde p hacia el Sol (para la sombra en el suelo)
  float plumeDepthToSun(vec3 p) {
    float depth = 0.0;
    float stepLength = 2.0;
    vec3 q = p + uSunDir * 1.0;
    for (int i = 0; i < 7; i++) {
      Plume plume = plumeAt(q);
      depth += plume.magnitude * plume.shape * stepLength;
      q += uSunDir * stepLength;
      stepLength *= 1.8;
    }
    return depth * uSmokeSigma;
  }
`
