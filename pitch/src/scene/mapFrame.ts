import type { BufferGeometry, Mesh } from 'three'
import { K, SCENE_UTM } from './coords'
import type { HeightAt } from './relief'

// La vista 3D de la app en la escena. La escena va en la cuadrícula UTM 30N de la imagen, con
// el norte de la cuadrícula arriba, y MapLibre pinta el mundo en Web Mercator, con el norte verdadero arriba: entre
// las dos hay casi 1° de giro y, a 40 km del centro, cientos de metros. Para que la escena acabe como la vista 3D, su
// suelo pasa al marco de MapLibre (`mapPoint`), y la cámara sale de la de MapLibre en ese marco (appView.ts).

/** WGS 84 y la zona 30N de UTM. */
const WGS84 = { a: 6_378_137, f: 1 / 298.257_223_563 }
const UTM = { k0: 0.9996, falseEasting: 500_000, centralMeridian: -3 }

const n = WGS84.f / (2 - WGS84.f)
/** El radio de la esfera rectificadora y los coeficientes de la serie de Krüger, de UTM a grados. */
const A = (WGS84.a / (1 + n)) * (1 + n ** 2 / 4 + n ** 4 / 64)
const BETA = [n / 2 - (2 / 3) * n ** 2 + (37 / 96) * n ** 3, n ** 2 / 48 + n ** 3 / 15, (17 / 480) * n ** 3]
const DELTA = [2 * n - (2 / 3) * n ** 2 - 2 * n ** 3, (7 / 3) * n ** 2 - (8 / 5) * n ** 3, (56 / 15) * n ** 3]

const DEG = 180 / Math.PI

/**
 * Los grados (lon, lat) de un punto de la escena (x, y en unidades, desde su centro): la UTM 30N de la imagen, sobre
 * WGS 84, con la serie de Krüger (milímetros en toda la zona).
 */
export function lonLatOf(x: number, y: number): [lon: number, lat: number] {
  const xi = (SCENE_UTM.north + y / K) / (UTM.k0 * A)
  const eta = (SCENE_UTM.east + x / K - UTM.falseEasting) / (UTM.k0 * A)
  let xiP = xi
  let etaP = eta
  BETA.forEach((beta, i) => {
    const j = 2 * (i + 1)
    xiP -= beta * Math.sin(j * xi) * Math.cosh(j * eta)
    etaP -= beta * Math.cos(j * xi) * Math.sinh(j * eta)
  })
  const chi = Math.asin(Math.sin(xiP) / Math.cosh(etaP))
  const lat = chi + DELTA.reduce((sum, delta, i) => sum + delta * Math.sin(2 * (i + 1) * chi), 0)
  const lon = UTM.centralMeridian / DEG + Math.atan2(Math.sinh(etaP), Math.cos(xiP))
  return [lon * DEG, lat * DEG]
}

/**
 * Dónde acaba la transición por defecto: la cámara de la vista 3D de la app, como la de MapLibre. El centro
 * (a 0 m: la app no lo pega al relieve), entre los dos fuegos y algo al sur; la inclinación, por debajo de los 60° en
 * que MapLibre pone la niebla del horizonte, así que no se ve el cielo; el rumbo, algo girado, como el botón 3D de la
 * app; y la distancia de la cámara al centro, en metros: el zoom sale de ella y del alto del mapa (`mapCamera`).
 */
export const TERRAIN_CAMERA = { center: [-4.47, 40.355] as const, pitch: 55, bearing: -10, distance: 47_000 }

/**
 * El color de la imagen del mapa de la app desde el de la escena, canal a canal (R, G, B): `gain · escena^gamma`, en
 * valores de 0 a 1 tal como se pintan. La escena enseña un render lineal de Sentinel-2, y el mapa de la app, una
 * descarga de Copernicus Browser en sRGB, mucho más clara. Ajustado el 15 oct con la escena y el mapa del 24 jul, en
 * el suelo sin capas de la transición a 1920 × 1080: la diferencia (ΔE76, mediana) bajó de 29 a 3,7. Ahora la app
 * abre su mapa con la ortofoto PNOA de fondo (`defaultBackground`), que es otra imagen: la curva no puede casarlas, y
 * el 16 oct solo se bajó la ganancia hasta igualar el color medio del suelo con la escena del 26 jul.
 */
export const MAP_LOOK = { gain: [0.717, 0.735, 1.021], gamma: [0.445, 0.398, 0.569] } as const

/** La circunferencia de la Tierra de MapLibre (su `earthRadius`), en metros. */
export const EARTH_CIRCUMFERENCE = 2 * Math.PI * 6_371_008.8

/** Web Mercator de MapLibre, de 0 a 1: x hacia el este y y hacia el sur (`mercatorXfromLng`, `mercatorYfromLat`). */
export const mercatorX = (lon: number) => (180 + lon) / 360
export const mercatorY = (lat: number) => (180 - DEG * Math.log(Math.tan(Math.PI / 4 + lat / (2 * DEG)))) / 360

/** Unidades de la escena por unidad de Web Mercator, a la latitud del centro de `TERRAIN_CAMERA`: MapLibre exagera el
 *  relieve a la escala de esa latitud, así que con ella el relieve de la escena va tal cual. */
export const MAP_SCALE = EARTH_CIRCUMFERENCE * Math.cos(TERRAIN_CAMERA.center[1] / DEG) * K

/** El centro de la escena, en Web Mercator. */
const ORIGIN = (() => {
  const [lon, lat] = lonLatOf(0, 0)
  return [mercatorX(lon), mercatorY(lat)] as const
})()

/**
 * Un punto (lon, lat) en el marco de la vista 3D: Web Mercator, como lo pinta MapLibre, con el origen en el centro de
 * la escena y en sus unidades (`MAP_SCALE`), +x al este y +y al norte verdadero.
 */
export function mapPoint(lon: number, lat: number): [x: number, y: number] {
  return [(mercatorX(lon) - ORIGIN[0]) * MAP_SCALE, -(mercatorY(lat) - ORIGIN[1]) * MAP_SCALE]
}

/**
 * Añade a un trozo de suelo de `flatteningPlane` (ground.ts) su forma en la vista 3D, como segundo morph target: cada
 * vértice en su sitio de Web Mercator (`mapPoint`) y a la altura de su relieve (`heightAt`, ya exagerado), sin la
 * curvatura de la Tierra ni lo que se levanta el trozo, como lo pinta MapLibre. La normal no cambia: con la escena como
 * la app, el suelo va sin luz. Solo en 3D: con `?transicion=2d`, el suelo es el de siempre.
 */
export function withMapShape<G extends BufferGeometry>(geometry: G, heightAt: HeightAt): G {
  const base = geometry.attributes.position!
  const shaped = base.clone()
  for (let i = 0; i < base.count; i++) {
    const x = base.getX(i)
    const y = base.getY(i)
    const [mx, my] = mapPoint(...lonLatOf(x, y))
    shaped.setXYZ(i, mx, my, heightAt(x, y))
  }
  geometry.morphAttributes.position = [...(geometry.morphAttributes.position ?? []), shaped]
  const normals = geometry.morphAttributes.normal
  if (normals) geometry.morphAttributes.normal = [...normals, geometry.attributes.normal!.clone()]
  return geometry
}

/** Lleva una malla de `withMapShape` a la forma de la vista 3D (0 = el suelo de siempre, 1 = el de MapLibre). */
export function toMapShape(mesh: Mesh, amount: number) {
  mesh.morphTargetInfluences![0] = 0
  mesh.morphTargetInfluences![1] = amount
}
