import { MathUtils, Matrix4, Vector3 } from 'three'

// Ejes y escala, los de construir.py de la 3D-02: +X este, +Y norte y +Z arriba, con el origen en el
// centro de la escena del incendio. La Tierra y la escena van a 1:100 (1 unidad = 100 m) y el
// satélite, a escala real (1 unidad = 1 m).

export const K = 0.01
export const EARTH_RADIUS = 6_371_000 * K // 63 710
export const ORBIT_ALTITUDE = 786_000 * K // 7 860: Sentinel-2

/**
 * La escena del 26 jul: la descarga de Sentinel-2 de la misma pasada que el par oficial de Ávila-Madrid
 * (data/external/sentinel2/sierra-oeste-2026/2026-07-26_S2A), la cuadrícula UTM 30N de bandas.tif,
 * 3864 × 2564 píxeles de 20 m. Su norte se desvía 0,97° del verdadero; aquí se toma como este-norte, que
 * a esta escala no se nota.
 */
export const SCENE = {
  lat: 40.37588,
  lon: -4.50145,
  width: 3864 * 20 * K, // 772,8
  height: 2564 * 20 * K, // 512,8
}

/** El centro de la escena en UTM 30N (metros): el de la cuadrícula de bandas.tif. */
export const SCENE_UTM = { east: 372_540, north: 4_470_560 }

/** Lo que ocupa el borde de la escena que se funde con su entorno, en fracción de cada lado. */
export const SCENE_FEATHER = { u: 0.04, v: 0.06 }

/**
 * El entorno de la escena: Sentinel-2 de la misma pasada, 310 × 250 km a 80 m/px (lo genera
 * pitch/scripts/entorno.py). Misma cuadrícula UTM 30N que la escena, desplazada (−1,9 km, +4,3 km).
 */
export const SURROUNDINGS = {
  center: new Vector3((370_640 - SCENE_UTM.east) * K, (4_474_840 - SCENE_UTM.north) * K, 0),
  width: (525_920 - 215_360) * K, // 3105,6
  height: (4_599_600 - 4_350_080) * K, // 2495,2
}

/** Lo que ocupa el borde del entorno que se funde con el globo (su imagen y su relieve), en fracción de cada lado. */
export const SURROUNDINGS_FEATHER = 0.08

/**
 * El relieve (Copernicus DEM, ver pitch/scripts/relieve.py): alturas en metros a 200 m, en la misma
 * cuadrícula que el entorno. Va exagerado ×2,5, lo habitual en vistas regionales: a 90 km de distancia
 * y con el Sol de mediodía (65°), a escala real casi no se lee.
 */
export const RELIEF = { width: 1553, height: 1248 }
export const RELIEF_SCALE = 2.5

/**
 * Un trozo de suelo sin humo a 20 m al oeste de la escena (pitch/scripts/parche.py), en su misma
 * cuadrícula: en el problema, el encuadre se sale de la escena por el oeste y el entorno, a 80 m, se
 * vería pixelado. Llega 32 unidades dentro de la escena, bajo su borde fundido.
 */
export const WEST_PATCH = {
  center: new Vector3((326_500 - SCENE_UTM.east) * K, (4_470_560 - SCENE_UTM.north) * K, 0),
  width: (337_100 - 315_900) * K, // 212
  height: (4_496_200 - 4_444_920) * K, // 512,8
}

/** La pasada de Sentinel-2A sobre la escena: 26 jul 2026, 11:20 UTC (metadatos.json de la escena), la del par oficial. */
export const PASS_TIME = Date.UTC(2026, 6, 26, 11, 20)

/** Hacia donde va el humo el 26 jul: al SSE, a 160° del norte (−70° desde el este), la del análisis del par oficial. */
export const WIND = new Vector3(Math.cos(MathUtils.degToRad(-70)), Math.sin(MathUtils.degToRad(-70)), 0)

/** La intensidad del Sol en la escena (la luz direccional de World.tsx). */
export const SUN_INTENSITY = 3

/** Hacia el Sol en la pasada (11:20 UTC) sobre el centro de la escena: acimut 141,9° y elevación 64,9° (algoritmo de la NOAA). */
export const SUN_DIRECTION = new Vector3(
  Math.sin(MathUtils.degToRad(141.9)) * Math.cos(MathUtils.degToRad(64.9)),
  Math.cos(MathUtils.degToRad(141.9)) * Math.cos(MathUtils.degToRad(64.9)),
  Math.sin(MathUtils.degToRad(64.9)),
)

/** El centro de la Tierra en la escena. */
export const EARTH_CENTER = new Vector3(0, 0, -EARTH_RADIUS)

/** El eje de los polos en la escena, hacia el norte. Girar alrededor de él en positivo es girar hacia el este. */
export const POLE = new Vector3(0, Math.cos(MathUtils.degToRad(SCENE.lat)), Math.sin(MathUtils.degToRad(SCENE.lat)))

/** La altura de un punto sobre la superficie de la Tierra. */
export function altitude(point: Vector3): number {
  return point.distanceTo(EARTH_CENTER) - EARTH_RADIUS
}

/**
 * De coordenadas terrestres (ECEF: origen en el centro de la Tierra, Z al polo norte y X a la
 * longitud 0) a la escena. Las filas son el este, el norte y el arriba del centro de la escena.
 */
export function ecefToScene(): Matrix4 {
  const la = MathUtils.degToRad(SCENE.lat)
  const lo = MathUtils.degToRad(SCENE.lon)
  const e = new Vector3(-Math.sin(lo), Math.cos(lo), 0)
  const n = new Vector3(-Math.sin(la) * Math.cos(lo), -Math.sin(la) * Math.sin(lo), Math.cos(la))
  const u = new Vector3(Math.cos(la) * Math.cos(lo), Math.cos(la) * Math.sin(lo), Math.sin(la))
  // prettier-ignore
  return new Matrix4().set(
    e.x, e.y, e.z, 0,
    n.x, n.y, n.z, 0,
    u.x, u.y, u.z, -EARTH_RADIUS,
    0, 0, 0, 1,
  )
}

/** Un punto de la superficie a esa latitud y longitud, en la escena. */
export function surfacePoint(lat: number, lon: number, height = 0): Vector3 {
  const la = MathUtils.degToRad(lat)
  const lo = MathUtils.degToRad(lon)
  return new Vector3(Math.cos(la) * Math.cos(lo), Math.cos(la) * Math.sin(lo), Math.sin(la))
    .multiplyScalar(EARTH_RADIUS + height)
    .applyMatrix4(ecefToScene())
}

/** Lo que baja la superficie de la Tierra a esa distancia del origen: así el terreno sigue la curvatura. */
export function curvatureDrop(x: number, y: number): number {
  return EARTH_RADIUS - Math.sqrt(EARTH_RADIUS ** 2 - x * x - y * y)
}
