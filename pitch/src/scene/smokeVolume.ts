import { MathUtils, Vector3 } from 'three'
import { K, RELIEF_SCALE, WIND } from './coords'

// El humo de la presentación es un penacho que sale de los frentes activos del 26 jul. Aquí se
// decide, en una rejilla 2D sobre la caja del humo, de dónde sale, cuánto llega a cada punto y a qué
// distancia viento abajo está de su fuego; la forma en altura, el detalle y la luz los pone el shader
// (plume.ts y smokeMaterial.ts). La imagen real solo marca hasta dónde llega la cola lejana.

/**
 * El penacho, en unidades reales de 100 m (el shader las exagera como el relieve): sube hasta una
 * altura final entre `heightWeak` (un frente débil, como el occidental) y `heightStrong` (el oriental),
 * la mitad de ella en los primeros `riseLength` viento abajo. Su semigrosor empieza en `radius0`
 * (la cortina sobre el frente) y crece con lo que sube y con la distancia.
 */
export const PLUME = {
  heightWeak: 24,
  heightStrong: 52,
  riseLength: 45,
  radius0: 6,
  radiusPerRise: 0.35,
  radiusPerDistance: 0.012,
  /** Cuánto se diluye al engordar: densidad × (radius0 / radio)^esto. */
  dilution: 0.7,
  /** Hasta dónde llega el humo de un fuego antes de apagarse (unidades de 100 m): 60 km. */
  length: 600,
}

/** El humo va exagerado en vertical como el relieve: si no, al lado de unas montañas 2,5 veces más altas parecería aplastado. */
export const SMOKE_EXAGGERATION = RELIEF_SCALE

/**
 * La caja del humo: la escena y, al S y SSE, hasta donde llega la cola real del penacho (unos 120 km, hasta
 * el borde del entorno Sentinel-2 del 26 jul). En altura, del suelo más bajo de esa zona (352 m) al techo
 * del penacho más alto sobre el suelo más alto (2141 m, en Gredos).
 */
export const SMOKE_BOX = {
  min: new Vector3(-390, -1180, 352 * K * RELIEF_SCALE),
  max: new Vector3(720, 260, 2141 * K * RELIEF_SCALE + (PLUME.heightStrong + 30) * SMOKE_EXAGGERATION),
}

/**
 * Cuánto humo hay en un píxel del True Color de la escena (0–1). El humo es gris (poco saturado) y algo
 * claro; el suelo está saturado y la cicatriz quemada es oscura. Umbrales medidos en la imagen del 24 jul.
 */
export function smokeMask(r: number, g: number, b: number): number {
  const value = Math.max(r, g, b)
  const saturation = value > 0 ? (value - Math.min(r, g, b)) / value : 0
  return MathUtils.clamp((value - 0.26) / 0.14, 0, 1) * MathUtils.clamp((0.3 - saturation) / 0.15, 0, 1)
}

/**
 * Cuánto fuego activo hay en un píxel del SWIR de la app (0–1): rojo o amarillo muy brillante (B12
 * alto, B8A menor), como mascara_fuego() de la 3D-02. La vegetación es verde y lo quemado, granate oscuro.
 */
export function fireMask(r: number, g: number, b: number): number {
  const clamp01 = (x: number) => MathUtils.clamp(x, 0, 1)
  const red = clamp01((r - 0.62) / 0.2) * clamp01((r - g - 0.18) / 0.15)
  const yellow = b < 0.6 ? clamp01((r - 0.85) / 0.1) * clamp01((g - 0.55) / 0.2) : 0
  return Math.max(red, yellow)
}


/** Desenfoque de caja separable, dos pasadas (casi gaussiano), con el borde repetido: un campo constante no cambia. */
function blur(grid: Float32Array, nx: number, ny: number, radius: number): Float32Array {
  let src = grid
  const pass = (horizontal: boolean) => {
    const out = new Float32Array(src.length)
    for (let j = 0; j < ny; j++) {
      for (let i = 0; i < nx; i++) {
        let sum = 0
        for (let d = -radius; d <= radius; d++) {
          const ii = horizontal ? Math.min(nx - 1, Math.max(0, i + d)) : i
          const jj = horizontal ? j : Math.min(ny - 1, Math.max(0, j + d))
          sum += src[ii + nx * jj]!
        }
        out[i + nx * j] = sum / (2 * radius + 1)
      }
    }
    src = out
  }
  for (let n = 0; n < 2; n++) {
    pass(true)
    pass(false)
  }
  return src
}

/**
 * El fuego activo: el de la máscara de fuego que tiene humo en la imagen a menos de unos 2 km. Una
 * cicatriz vieja también sale roja en el SWIR, pero no echa humo (medido en la escena del 24 jul:
 * mediana del humo cercano de 0,06 en el frente oeste, de 0,19 en el este y de 0,004 en el resto).
 * `fire` y `smoke` son rejillas fila a fila; `cell`, el tamaño de la celda.
 */
export function activeFire(
  fire: Float32Array,
  smoke: Float32Array,
  nx: number,
  ny: number,
  [sx, sy]: readonly [number, number],
): Float32Array {
  const near = blur(smoke, nx, ny, Math.max(1, Math.round(20 / Math.min(sx, sy))))
  return fire.map((f, n) => f * MathUtils.smoothstep(near[n]!, 0.01, 0.04))
}

/**
 * De dónde sale el humo, a partir del fuego activo de la rejilla (`activeFire`):
 * - `source` (0–1): a lo largo de todo el frente, aunque el frente del SWIR esté a trozos. El humo de
 *   un incendio sale como una cortina continua, no en columnitas sueltas;
 * - `intensity` (0–1): cuánto arde alrededor (en unos 2 km). Decide cuánto sube el penacho: el frente
 *   oriental, compacto, da 1; el occidental, largo y a trozos, bastante menos.
 */
export function plumeSources(
  fire: Float32Array,
  nx: number,
  ny: number,
  [sx, sy]: readonly [number, number],
): { source: Float32Array; intensity: Float32Array } {
  const along = blur(fire, nx, ny, Math.max(1, Math.round(8 / Math.min(sx, sy))))
  const around = blur(fire, nx, ny, Math.max(1, Math.round(20 / Math.min(sx, sy))))
  // un frente débil (el occidental) también echa una cortina densa
  const source = along.map((f) => MathUtils.smoothstep(f, 0.005, 0.03))
  const intensity = around.map((f, n) => (source[n]! > 0 ? Math.min(1, f / 0.09) ** 0.7 : 0))
  return { source, intensity }
}

/** Media apertura del penacho: se ensancha como un cono de unos 20° a favor del viento. */
const PLUME_SPREAD = Math.tan(MathUtils.degToRad(20))

/**
 * El penacho en la rejilla 2D: se barre la rejilla a favor del viento y cada celda hereda lo que le
 * llega de viento arriba, apagado con la distancia (`length`, en unidades) y abierto hacia los lados
 * como un cono (`PLUME_SPREAD`), sin diluirse: la cola real del 24 jul mide 30–40 km de ancho a 80 km
 * del fuego. Da, en cada celda:
 * - `strength`: cuánto humo llega;
 * - `distance`: a qué distancia viento abajo está del fuego del que viene (de ella depende cuánto ha
 *   subido el penacho);
 * - `intensity`: la de ese fuego, sin apagarse.
 * Una sola pasada, en lugar de buscar hacia atrás desde cada celda. Al final se suaviza (`smoothing`
 * celdas): un frente a trozos deja filamentos que, al subir, saldrían como un peine. Rejillas fila a
 * fila desde el sur; `cell` es el tamaño de la celda.
 */
export function plumeField(
  source: Float32Array,
  intensity: Float32Array,
  nx: number,
  ny: number,
  [sx, sy]: readonly [number, number],
  length: number,
  smoothing = 0,
): { strength: Float32Array; distance: Float32Array; intensity: Float32Array } {
  const strength = new Float32Array(nx * ny)
  const distance = new Float32Array(nx * ny)
  const carried = new Float32Array(nx * ny)
  // un paso viento arriba de más de una celda: así las cuatro celdas que se interpolan ya están hechas
  const back = 1.5 * Math.max(sx, sy)
  const decay = Math.exp(-back / length)
  /** Lo que hay en (x, y), interpolado; la distancia y la intensidad, pesadas por la fuerza. */
  const sample = (x: number, y: number) => {
    const fi = x / sx
    const fj = y / sy
    const i0 = Math.floor(fi)
    const j0 = Math.floor(fj)
    if (i0 < 0 || j0 < 0 || i0 >= nx - 1 || j0 >= ny - 1) return { s: 0, d: 0, i: 0 }
    const tx = fi - i0
    const ty = fj - j0
    let s = 0
    let d = 0
    let c = 0
    for (const [di, dj, w] of [
      [0, 0, (1 - tx) * (1 - ty)],
      [1, 0, tx * (1 - ty)],
      [0, 1, (1 - tx) * ty],
      [1, 1, tx * ty],
    ] as const) {
      const n = i0 + di + nx * (j0 + dj)
      const ws = w * strength[n]!
      s += ws
      d += ws * distance[n]!
      c += ws * carried[n]!
    }
    return s > 0 ? { s, d: d / s, i: c / s } : { s: 0, d: 0, i: 0 }
  }
  const order = Array.from({ length: nx * ny }, (_, n) => n)
  const along = (n: number) => (n % nx) * sx * WIND.x + Math.floor(n / nx) * sy * WIND.y
  order.sort((a, b) => along(a) - along(b))
  const ax = -WIND.y * back * PLUME_SPREAD
  const ay = WIND.x * back * PLUME_SPREAD
  for (const n of order) {
    const x = (n % nx) * sx - WIND.x * back
    const y = Math.floor(n / nx) * sy - WIND.y * back
    let best = sample(x, y)
    for (const side of [sample(x + ax, y + ay), sample(x - ax, y - ay)]) {
      if (0.92 * side.s > best.s) best = { ...side, s: 0.92 * side.s }
    }
    const upwind = decay * best.s
    if (source[n]! >= upwind) {
      strength[n] = source[n]!
      distance[n] = 0
      carried[n] = intensity[n]!
    } else {
      strength[n] = upwind
      distance[n] = best.d + back
      carried[n] = best.i
    }
  }
  if (smoothing <= 0) return { strength, distance, intensity: carried }
  // la distancia y la intensidad se suavizan pesadas por la fuerza: el borde sin humo no las arrastra a 0
  const smooth = blur(strength, nx, ny, smoothing)
  const weighted = (grid: Float32Array) => {
    const mixed = blur(grid.map((v, n) => v * strength[n]!), nx, ny, smoothing)
    return mixed.map((v, n) => (smooth[n]! > 1e-6 ? v / smooth[n]! : 0))
  }
  return { strength: smooth, distance: weighted(distance), intensity: weighted(carried) }
}
