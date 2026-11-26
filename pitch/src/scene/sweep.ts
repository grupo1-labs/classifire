import { useFrame } from '@react-three/fiber'
import { Color, Vector2, Vector4 } from 'three'
import { useSceneValue } from '../deck/sceneValue'
import { useAppValue } from '../app/appLink'
import { appFit } from './appFit'
import { SWATH_WIDTH, TRACK, scanAlong } from './orbit'
import { SMOKE_BOX } from './smokeVolume'

/** El color de la línea de barrido y de la franja del MSI: el del haz de la 3D-02, en lineal. */
export const SWEEP_COLOR = new Color(0.25, 1.0, 0.85)

/** Lo que se funde el borde de lo ya visto, a cada lado de la línea (unidades: 100 m). */
const EDGE = 1.5

/** Los uniforms del barrido, los mismos objetos para el suelo y el humo: se mueven una vez por fotograma. */
export interface SweepUniforms {
  /** xy: hacia donde vuela (`TRACK`); z: dónde está la línea a lo largo de la traza (`scanAlong`); w: cuánto se ve (`swir`, 0–1). */
  uScan: { value: Vector4 }
  /** x: medio ancho de la franja; y: lo que se funde el borde. */
  uSwath: { value: Vector2 }
  /** Lo que queda del humo 3D y de su sombra (1 − `smokeCleared`): desde la clave, 0. */
  uSmokeLeft: { value: number }
  /** Cuánto encaja el suelo con la app (el valor de escena `app`, ver `useAppValue`): 1 en la transición. */
  uApp: { value: number }
  /**
   * 1 si la transición acaba en la vista 3D de la app (la de por defecto, ver `appFit`): al encajar con ella, el suelo
   * va sin la cortina de su visor, en True Color y con el color de la imagen de su mapa (`MAP_LOOK`). 0, en 2D.
   */
  uTerrainView: { value: number }
}

/**
 * Lo que ya ha visto Sentinel-2 en un punto del plano este-norte de la escena (0–1): lo que su línea de
 * barrido ha dejado atrás, dentro de la franja de 290 km. Lo usan el suelo (pasa a SWIR y sin la sombra
 * del humo) y el humo (desaparece: el SWIR lo atraviesa). La línea es un plano vertical, el de la
 * franja que ve el MSI desde 786 km, así que corta el humo de arriba abajo.
 */
export const SWEEP_GLSL = /* glsl */ `
  uniform vec4 uScan;
  uniform vec2 uSwath;
  uniform float uSmokeLeft;
  uniform float uApp;
  uniform float uTerrainView;

  float sweepInside(vec2 p) {
    float across = abs(dot(p, vec2(uScan.y, -uScan.x)));
    return 1.0 - smoothstep(uSwath.x - 4.0 * uSwath.y, uSwath.x, across);
  }

  float scanned(vec2 p) {
    float behind = smoothstep(-uSwath.y, uSwath.y, uScan.z - dot(p, uScan.xy));
    return uScan.w * behind * sweepInside(p);
  }

  // del todo detrás de la línea y dentro de la franja, pasados los bordes que funde scanned(): ahí vale uScan.w. Es un
  // semiplano dentro de una franja (convexo): si dos puntos lo están, también todo lo que hay entre ellos
  bool fullyScanned(vec2 p) {
    return uScan.z - dot(p, uScan.xy) >= uSwath.y && abs(dot(p, vec2(uScan.y, -uScan.x))) <= uSwath.x - 4.0 * uSwath.y;
  }

  // la línea de barrido en el suelo (0–1): un núcleo fino y un halo que se abre detrás, en lo ya visto
  float scanLine(vec2 p) {
    float d = uScan.z - dot(p, uScan.xy);
    float core = 1.0 - smoothstep(0.0, 0.8, abs(d));
    float trail = d > 0.0 ? exp(-d / 6.0) * 0.18 : 0.0;
    return uScan.w * (core + trail) * sweepInside(p);
  }
`

/** Los uniforms del barrido, con la línea aún sin ver nada. Los mueve `Sweep`. */
export function createSweep(): SweepUniforms {
  return {
    uScan: { value: new Vector4(TRACK.x, TRACK.y, 0, 0) },
    uSwath: { value: new Vector2(SWATH_WIDTH / 2, EDGE) },
    uSmokeLeft: { value: 1 },
    uApp: { value: 0 },
    uTerrainView: { value: appFit.terrainView },
  }
}

/**
 * Mueve los uniforms del barrido en cada fotograma con los valores de escena `pass` (dónde va el
 * satélite), `swir` (cuánto se ve lo que ya ha visto), `smokeCleared` (si el humo ya se ha ido) y `app`
 * (si el suelo encaja con la app). Va
 * aparte y sin hijos porque lee el mazo, así que
 * se vuelve a renderizar al cambiar de diapositiva: `World` no, y así no se recalcula nada de la escena.
 */
export function Sweep({ uniforms }: { uniforms: SweepUniforms }) {
  // lo ya visto se funde siempre, aunque la diapositiva corte `pass` (el corte es para el satélite): si saltara, el
  // suelo cambiaría de golpe, como al volver de la clave a Sentinel-2, de SWIR a True Color en un fotograma. Así la
  // línea rebobina. Al avanzar a una diapositiva que corta no se nota, porque ahí `swir` vale 0
  const pass = useSceneValue('pass', { cut: false })
  const swir = useSceneValue('swir')
  const cleared = useSceneValue('smokeCleared')
  const app = useAppValue()
  useFrame(() => {
    uniforms.uScan.value.z = scanAlong(pass())
    uniforms.uScan.value.w = swir()
    uniforms.uSmokeLeft.value = 1 - cleared()
    uniforms.uApp.value = app()
  })
  return null
}

/** Las esquinas de la caja del humo a lo largo de la traza: con la línea más allá de todas, ya no queda humo que pintar. */
const SMOKE_ALONG = Math.max(
  ...[SMOKE_BOX.min.x, SMOKE_BOX.max.x].flatMap((x) => [SMOKE_BOX.min.y, SMOKE_BOX.max.y].map((y) => x * TRACK.x + y * TRACK.y)),
)

/**
 * Si ya no queda humo que pintar: el satélite ha visto toda su caja y se enseña del todo, o el humo ya se
 * ha ido (`smokeCleared`). Entonces el humo no se pinta.
 */
export function smokeGone(uniforms: SweepUniforms): boolean {
  const { z, w } = uniforms.uScan.value
  return (w >= 0.999 && z > SMOKE_ALONG + EDGE) || uniforms.uSmokeLeft.value <= 0.001
}
