import { Color, Float32BufferAttribute, MathUtils, MeshStandardMaterial, NoColorSpace, PlaneGeometry, Vector4, type Texture } from 'three'
import { curvatureDrop } from './coords'
import { MAP_LOOK } from './mapFrame'
import { PLUME_GLSL, plumeUniforms, type PlumeTextures } from './plume'
import { SWEEP_COLOR, SWEEP_GLSL, type SweepUniforms } from './sweep'

/** Cuánto se ven las llamas según hacia dónde mira la cámara (`forwardZ`, la z de su dirección): del todo en oblicuo y nada en vertical. */
export function flameVisibility(forwardZ: number): number {
  return 1 - MathUtils.smoothstep(-forwardZ, 0.8, 0.95)
}

/**
 * Un rectángulo de suelo (en el plano este-norte de la escena) con el relieve y la curvatura de la
 * Tierra, `lift` unidades por encima: el globo tiene caras planas que, entre vértices, quedan hasta
 * 200 m por debajo de la esfera. Los vértices van cada `spacing` unidades.
 */
export function curvedPlane(
  width: number,
  height: number,
  centerX: number,
  centerY: number,
  lift: number,
  spacing: number,
  heightAt: (x: number, y: number) => number,
) {
  const segments = Math.max(16, Math.round(width / spacing))
  const geometry = new PlaneGeometry(width, height, segments, Math.max(16, Math.round(height / spacing)))
  geometry.translate(centerX, centerY, 0)
  const position = geometry.attributes.position!
  for (let i = 0; i < position.count; i++) {
    const x = position.getX(i)
    const y = position.getY(i)
    position.setZ(i, lift - curvatureDrop(x, y) + heightAt(x, y))
  }
  geometry.computeVertexNormals()
  return geometry
}

/**
 * Un `curvedPlane` con su forma aplanada como morph target: el mismo rectángulo a `lift` unidades del plano
 * z = 0, sin relieve ni curvatura y con la normal hacia arriba. Así la transición a la app aplana
 * el suelo con `flatten` (appFit.ts), sin shaders propios. Va en una malla creada en código (`new Mesh`), que nace con el
 * morph target preparado; una `<mesh>` de JSX lo prepara tarde y Preload falla al pintarla.
 */
export function flatteningPlane(...args: Parameters<typeof curvedPlane>): PlaneGeometry {
  const geometry = curvedPlane(...args)
  const lift = args[4]
  const flat = geometry.attributes.position!.clone()
  const up = new Float32BufferAttribute(flat.count * 3, 3)
  for (let i = 0; i < flat.count; i++) {
    flat.setZ(i, lift)
    up.setXYZ(i, 0, 0, 1)
  }
  geometry.morphAttributes.position = [flat]
  geometry.morphAttributes.normal = [up]
  return geometry
}

/** Un rectángulo vacío para `GroundImages.under`: nada tapa el trozo de suelo. */
export const NOTHING_UNDER = new Vector4(1, 1, -1, -1)

/** Cuánta saturación se da a las imágenes Sentinel-2 del suelo (1 = tal cual): un toque, que más se ve irreal. */
export const GROUND_SATURATION = 1.12

/**
 * Y al SWIR, más: sus verdes, su granate y su naranja son colores muy saturados, y el tono de la escena
 * (AgX) los deja pastel. Con esto se parece al SWIR que enseña la app.
 */
export const SWIR_SATURATION = 1.6

/** Una imagen Sentinel-2 con el render de la app (reflectancia lineal × 2,5), sin decodificar como sRGB. */
function linear(map: Texture): Texture {
  const texture = map.clone()
  texture.colorSpace = NoColorSpace
  texture.anisotropy = 8
  return texture
}

/** La sombra del humo es algo más suave que su densidad sin detalle: los bultos dejan huecos. */
const SHADOW_SCALE = 0.7

/**
 * Las llamas, en lineal. El tono de la escena (AgX) deja pastel cualquier naranja intenso: una zona
 * entera así sale como una mancha salmón. Por eso son trazos finos y muy intensos: el núcleo sale
 * blanco crema y el halo del bloom, naranja tostado. A 92 km (el incendio), el trazo ocupa menos de
 * un píxel y el mipmap lo apaga: de ahí la intensidad.
 */
const FLAME_COLOR = new Color(1.0, 0.25, 0.04)
const FLAME_INTENSITY = 12

/** Lo que brilla la línea de barrido: con el bloom (umbral 1), un trazo fino con halo. */
const SCAN_LINE_INTENSITY = 6

/** Las imágenes de un trozo de suelo, todas con las mismas coordenadas. */
export interface GroundImages {
  /** La imagen real, con su humo dibujado: solo se ve en la transición a la app, como en el visor. */
  map: Texture
  /** La imagen sin humo (pitch/scripts/sin_humo.py): el suelo de la presentación. */
  clear: Texture
  /** El SWIR: lo que ya ha visto la línea de barrido. Sin él, el trozo se desvanece ahí y deja ver lo que tiene debajo. */
  swir?: Texture
  /** Dónde se ve el trozo (0–1): el borde que se funde con lo de debajo. */
  alpha: Texture
  /** La máscara de las llamas, si las hay. */
  flames?: Texture
  /**
   * Dónde lo tapa del todo otro trozo de suelo, que va encima (x0, y0, x1, y1 en la escena): ahí, mientras el suelo se
   * ve del todo, no se pinta, ni se mira la sombra del humo. Sin él, se pinta entero.
   */
  under?: Vector4
}

/**
 * El material del suelo: la imagen Sentinel-2 sin humo (`clear`), oscurecida por la sombra del
 * penacho: desde cada punto se mira cuánto humo hay hacia el Sol (con el mismo penacho que el humo,
 * plume.ts). Así, el único humo es el 3D, con sus sombras, en todas las vistas. Lo que ya ha visto la
 * línea de barrido (`sweep`, ver sweep.ts) pasa al SWIR, sin la sombra del humo ni las llamas, y la
 * línea brilla en el suelo. En la transición a la app (`uApp` de sweep.ts), el suelo pasa a
 * ser lo que enseña su visor: la imagen real (`map`, con su humo dibujado), sin sombra ni llamas, con su
 * color tal cual y la cortina del visor, True Color a la izquierda del centro de la escena y SWIR a la
 * derecha, sin luz ni bruma. Si acaba en la vista 3D (`uTerrainView`), sin cortina, sin humo (el mapa de
 * la app pone la ortofoto) y con el color de `MAP_LOOK`. Las
 * imágenes se usan tal cual, sin decodificar como sRGB, y así casan con la textura de la NASA. Se crea
 * en código y no como prop de JSX porque R3F marca como sRGB toda textura que se le pasa a `map`.
 */
export function groundMaterial({ map, clear, swir, alpha, flames, under }: GroundImages, plume: PlumeTextures, sweep: SweepUniforms) {
  const uniforms = {
    ...plumeUniforms(plume),
    ...sweep,
    uClearMap: { value: linear(clear) },
    uSwirMap: { value: swir ? linear(swir) : null },
    uScanLine: { value: SWEEP_COLOR.clone().multiplyScalar(SCAN_LINE_INTENSITY) },
    uShadowScale: { value: SHADOW_SCALE },
    // la imagen es un render lineal y se ve algo lavada. Vuelve a 1 al encajar con la app, que
    // la enseña tal cual
    uSaturation: { value: GROUND_SATURATION },
    uSwirSaturation: { value: SWIR_SATURATION },
    // las llamas se ven en las vistas oblicuas y se apagan al mirar en vertical: desde el satélite, en
    // True Color, de día no se ven (para eso está la SWIR)
    uFlameVisibility: { value: 1 },
    // un rectángulo vacío si nada lo tapa
    uUnder: { value: under ?? NOTHING_UNDER },
  }
  const material = new MeshStandardMaterial({ map: linear(map), alphaMap: alpha, transparent: true, roughness: 0.92, metalness: 0 })
  if (swir) material.defines = { SWIR_MAP: '' }
  if (flames) {
    material.emissiveMap = flames
    material.emissive = FLAME_COLOR
    material.emissiveIntensity = FLAME_INTENSITY
  }
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms)
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vGroundPos;')
      .replace('#include <project_vertex>', '#include <project_vertex>\nvGroundPos = (modelMatrix * vec4(transformed, 1.0)).xyz;')
    shader.fragmentShader = shader.fragmentShader
      .replace(
        '#include <common>',
        `#include <common>
        ${PLUME_GLSL}
        ${SWEEP_GLSL}
        uniform sampler2D uClearMap;
        uniform sampler2D uSwirMap;
        uniform vec3 uScanLine;
        uniform float uShadowScale;
        uniform float uSaturation;
        uniform float uSwirSaturation;
        uniform float uFlameVisibility;
        uniform vec4 uUnder;
        const vec3 MAP_LOOK_GAIN = vec3(${MAP_LOOK.gain.join(', ')});
        const vec3 MAP_LOOK_GAMMA = vec3(${MAP_LOOK.gamma.join(', ')});
        varying vec3 vGroundPos;`,
      )
      .replace(
        '#include <map_fragment>',
        `// las derivadas, antes del discard y fuera de los if: así cada lectura de más abajo filtra igual que sin ellos
        vec2 uvDx = dFdx(vMapUv);
        vec2 uvDy = dFdy(vMapUv);
        // lo que tapa otro trozo de suelo, opaco, no se pinta (con el suelo apagándose, desde el espacio, sí se ve)
        if (opacity >= 1.0 && all(greaterThan(vGroundPos.xy, uUnder.xy)) && all(lessThan(vGroundPos.xy, uUnder.zw))) discard;
        // lo que ya ha visto el satélite sale en SWIR; un trozo sin SWIR se desvanece y deja ver el de debajo.
        // Al encajar con la app, la cortina de su visor: SWIR a la derecha del centro de la imagen. En la vista 3D
        // (uTerrainView), True Color, como su mapa
        float seen = mix(scanned(vGroundPos.xy), (1.0 - uTerrainView) * step(0.0, vGroundPos.x), uApp);
        // Solo se lee lo que cuenta: la imagen sin humo donde aún no se ha visto, la real solo en la transición a la
        // app que acaba en su visor y el SWIR solo en lo ya visto (las tres son JPG, opacas). En la vista 3D, el mapa
        // de la app pone la ortofoto, sin humo: el suelo sigue sin humo
        vec4 groundColor = vec4(1.0);
        #ifdef SWIR_MAP
        bool unseen = seen < 1.0;
        #else
        bool unseen = true;
        #endif
        if (unseen) {
          groundColor = textureGrad(uClearMap, vMapUv, uvDx, uvDy);
          if (uApp > 0.0 && uTerrainView < 0.5) groundColor = mix(textureGrad(map, vMapUv, uvDx, uvDy), groundColor, 1.0 - uApp);
        }
        #ifdef SWIR_MAP
        if (seen > 0.0) groundColor.rgb = mix(groundColor.rgb, textureGrad(uSwirMap, vMapUv, uvDx, uvDy).rgb, seen);
        #else
        groundColor.a *= 1.0 - seen;
        #endif
        float groundLuma = dot(groundColor.rgb, vec3(0.2126, 0.7152, 0.0722));
        float saturation = mix(mix(uSaturation, uSwirSaturation, seen), 1.0, uApp);
        groundColor.rgb = max(mix(vec3(groundLuma), groundColor.rgb, saturation), 0.0);
        diffuseColor *= groundColor;
        // la sombra del humo tapa el Sol; el cielo y la luz que dispersa el propio humo siguen llegando. En lo
        // ya visto no hay sombra (el SWIR es la imagen tal cual), ni en ningún sitio cuando el humo se ha ido
        float shade = (1.0 - uApp) * (1.0 - seen) * uSmokeLeft;
        if (shade > 0.001) {
          float smokeLight = exp(-plumeDepthToSun(vGroundPos) * uShadowScale);
          diffuseColor.rgb *= mix(1.0, 0.25 + 0.75 * smokeLight, shade);
        }`,
      )
      .replace(
        '#include <emissivemap_fragment>',
        `#include <emissivemap_fragment>
        totalEmissiveRadiance *= (1.0 - uApp) * uFlameVisibility * (1.0 - seen);
        totalEmissiveRadiance += uScanLine * scanLine(vGroundPos.xy);`,
      )
      .replace(
        '#include <fog_fragment>',
        `#include <fog_fragment>
        // al encajar con la app, la imagen tal cual, sin luz ni bruma: con el tono de la escena apagado
        // (World.tsx), en pantalla salen los mismos colores que en su visor. En la vista 3D, con los de la imagen de
        // su mapa, que va en sRGB (MAP_LOOK)
        vec3 appColor = groundColor.rgb;
        if (uTerrainView > 0.5) appColor = clamp(MAP_LOOK_GAIN * pow(max(appColor, vec3(1e-4)), MAP_LOOK_GAMMA), 0.0, 1.0);
        gl_FragColor.rgb = mix(gl_FragColor.rgb, sRGBTransferEOTF(vec4(appColor, 1.0)).rgb, uApp);`,
      )
  }
  material.customProgramCacheKey = () => `ground-smoke${flames ? '-flames' : ''}${swir ? '-swir' : ''}`
  return { material, uniforms }
}
