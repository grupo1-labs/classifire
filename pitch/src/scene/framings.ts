import { MathUtils, Vector3 } from 'three'
import { upFor, type Framing } from '../deck/framing'
import { FPS, animate, type Keys } from '../deck/timeline'
import { EARTH_CENTER, EARTH_RADIUS, POLE, surfacePoint } from './coords'
import { satelliteAttitude, satellitePosition } from './orbit'

// Los encuadres de las diapositivas. Los fijos se pueden buscar a mano: tecla C, mover, tecla P.

/** Unos 7° al suroeste de la vertical del incendio (cada grado son 111 km de Tierra). */
const COVER_DIRECTION = new Vector3(-0.05, -0.12, 1).normalize()

/** Desde el centro de la Tierra: lo bastante lejos para que la textura de la NASA no se vea borrosa y el globo quepa entero. */
const COVER_DISTANCE = 3.6 * EARTH_RADIUS

/** El norte de la escena: lo de arriba de las vistas en vertical, como en un mapa. */
const NORTH = new Vector3(0, 1, 0)

/** Lo que dura la órbita de la portada: 10 min, más de lo que se va a estar en ella. */
export const COVER_FRAMES = 10 * 60 * FPS

/** El vaivén de la portada: la cámara va y viene ±3° alrededor del eje de los polos, en 3 min. */
const COVER_SWAY = { degrees: 3, seconds: 180 }

/**
 * Portada: la Tierra con la Península a la derecha. La cámara va y viene despacio alrededor de ella
 * (`COVER_SWAY`): empieza hacia el oeste, así que la Tierra parece girar como gira de verdad, y las
 * estrellas pasan detrás. No gira sin tope: la Península no se va por mucho que se espere.
 */
export function coverFraming(frame: number): Framing {
  const orbit = -MathUtils.degToRad(COVER_SWAY.degrees) * Math.sin((2 * Math.PI * frame) / FPS / COVER_SWAY.seconds)
  const position = EARTH_CENTER.clone().addScaledVector(COVER_DIRECTION.clone().applyAxisAngle(POLE, orbit), COVER_DISTANCE)
  // se mira a la izquierda del centro de la Tierra para dejarla a la derecha y el título a la izquierda
  const forward = EARTH_CENTER.clone().sub(position).normalize()
  const right = forward.clone().cross(upFor(position, EARTH_CENTER)).normalize()
  return { position, target: EARTH_CENTER.clone().addScaledVector(right, -0.45 * EARTH_RADIUS), lens: 35 }
}

/**
 * El incendio: la zona del problema, más lejos y en oblicuo (vista 3D), con los dos fuegos del 26 jul
 * y la base de sus columnas de humo. Los frentes están en (−127, −51) y (118, 17), según el análisis, y
 * los penachos salen de ellos hacia el SSE. La cámara, baja, empieza al sur y mira al norte, como la vista vertical
 * del problema, que llega sin girar, y rodea el centro a 8° por minuto.
 */
export const FIRE_ORBIT = {
  /** Entre los dos fuegos, a media altura del humo (el suelo está a unos 1000 m, exagerado ×2,5). */
  center: new Vector3(-5, -40, 50),
  /** 92 km hasta el centro. */
  distance: 920,
  /** Grados sobre el horizonte. */
  elevation: 40,
  /** Desde dónde mira al empezar: el sur (rumbo desde el centro, en grados). */
  azimuth: 180,
  lens: 35,
}

/** Lo que dura la órbita: 10 min, más de lo que se va a estar en la diapositiva. */
export const FIRE_ORBIT_FRAMES = 10 * 60 * FPS

/** Cuánto se desplaza el punto al que se mira hacia la izquierda del encuadre: así el penacho queda a la derecha del texto. */
export const FIRE_TEXT_ROOM = 110

export function fireFraming(frame: number): Framing {
  const azimuth = MathUtils.degToRad(FIRE_ORBIT.azimuth + (8 / 60) * (frame / FPS))
  const elevation = MathUtils.degToRad(FIRE_ORBIT.elevation)
  const offset = new Vector3(
    Math.cos(elevation) * Math.sin(azimuth),
    Math.cos(elevation) * Math.cos(azimuth),
    Math.sin(elevation),
  ).multiplyScalar(FIRE_ORBIT.distance)
  const position = FIRE_ORBIT.center.clone().add(offset)
  // la derecha del encuadre, en horizontal: perpendicular a la dirección en que se mira
  const right = new Vector3(-offset.y, offset.x, 0).normalize()
  return { position, target: FIRE_ORBIT.center.clone().addScaledVector(right, -FIRE_TEXT_ROOM), lens: FIRE_ORBIT.lens }
}

/**
 * El problema: en vertical sobre el fuego occidental y con el norte arriba, como lo ve el satélite.
 * Su frente (en el borde sur de la cicatriz, hacia (−127, −51)) y su humo, que sale hacia el SSE y lo
 * tapa, quedan a la derecha del texto. La cámara va a 600 unidades: unos 56 km sobre ese suelo, ya
 * exagerado; más cerca, la imagen de 20 m/px se ve pixelada en una pantalla grande.
 */
export const PROBLEM: Framing = { position: [-170, -110, 600], target: [-170, -110, 0], lens: 35 }

/**
 * El análisis: en vertical y con el norte arriba, como el visor de la app, sobre la escena entera
 * (772,8 × 512,8 unidades), que queda a la derecha de la leyenda, en el 70 % derecho de la pantalla.
 * El ancho que se ve no cambia con la proporción de la pantalla (`lensToFov`), así que a 4:3 cabe igual.
 */
export const ANALYSIS: Framing = { position: [-176, 0, 1140], target: [-176, 0, 0], lens: 35 }

/**
 * Cómo funciona y resultados: en vertical y con el norte arriba, como el visor de la app, sobre la
 * zona que cartografió Copernicus EMS el 26 jul (de x = 28 a 331 e y = −151 a 190: la mitad este de la
 * imagen oficial). La zona queda a la derecha del texto, que ocupa el 40 % izquierdo de la pantalla.
 */
export const RESULTS: Framing = { position: [31, 20, 727], target: [31, 20, 0], lens: 35 }

/** Sobre el Atlántico, frente a Lisboa: la Península queda a su derecha. A 2900 km, la ve entera con la focal de 35 mm. */
const PENINSULA_VIEW = { lat: 40, lon: -9.8, altitude: 29_000 }

/**
 * «¿Por qué fiarse?»: la Península entera, en vertical y con el norte arriba, como un mapa, con los tres
 * incendios. La cámara mira a la costa de Portugal, así que la Península queda entre la capa de texto (la mitad
 * izquierda) y la columna de tarjetas de las marcas (`cardBox`, en threeFires.ts). El ancho que se ve no cambia con
 * la proporción de la pantalla, así que a 4:3 cabe igual, con más mar arriba y abajo. Lo comprueba `framings.test.ts`.
 */
export const PENINSULA: Framing = (() => {
  const { lat, lon, altitude } = PENINSULA_VIEW
  const target = surfacePoint(lat, lon)
  const zenith = target.clone().sub(EARTH_CENTER).normalize()
  const north = surfacePoint(lat + 0.01, lon).sub(target).normalize()
  return { position: target.clone().addScaledVector(zenith, altitude), target, up: north, lens: 35 }
})()

/** Un tramo de la pasada de Sentinel-2, en segundos de su órbita (0 = sobre la escena; ver orbit.ts). */
export interface Pass {
  from: number
  to: number
}

/**
 * Lo que necesita una diapositiva para reproducir un tramo de la pasada a velocidad real: sus
 * fotogramas y las claves del valor de escena `pass`, lineales (un segundo de órbita por segundo).
 */
export function passTrack({ from, to }: Pass): { frames: readonly [number, number]; keys: Keys } {
  const frames = (to - from) * FPS
  return {
    frames: [0, frames],
    keys: [
      [0, from, 'linear'],
      [frames, to],
    ],
  }
}

/**
 * Sentinel-2: la pasada del 26 jul desde 400 km al norte de la escena (sobre el Cantábrico) hasta
 * 130 km (Segovia), sin llegar aún al entorno de la escena. 40 s, más de lo que se va a estar.
 */
export const SENTINEL_PASS: Pass = { from: -60, to: -20 }

/** De los ejes del satélite en ese segundo (X hacia donde vuela, Y a su izquierda y Z al cenit) a la escena. */
function satelliteAxes(seconds: number) {
  const satellite = satellitePosition(seconds)
  const attitude = satelliteAttitude(seconds)
  return (x: number, y: number, z: number) => new Vector3(x, y, z).applyQuaternion(attitude).add(satellite)
}

/**
 * Sentinel-2: la Península desde arriba, con el norte arriba, como un mapa, y el satélite flotando
 * encima. La cámara va con él, 19 m por delante y 40 m por encima, y mira abajo, algo atrás y a su
 * derecha: así el satélite queda arriba a la derecha del texto y, debajo, a 786 km, su línea de
 * barrido, que baja por el mapa hacia el sur. Entre los dos, la franja que ve el MSI.
 */
export function sentinelFraming(frame: number): Framing {
  const local = satelliteAxes(SENTINEL_PASS.from + frame / FPS)
  return { position: local(19, 0, 40), target: local(19 - 20, -30, 40 - 100), up: NORTH, lens: 24 }
}

/**
 * La clave: la línea de barrido cruza el encuadre del problema de norte a sur. No llega antes que la
 * cámara: cuando esta se para (a los 4 s), la línea está justo fuera del encuadre, al norte, y entra
 * enseguida (a 4:3 antes que a 16:9, en menos de 1 s). Lo cruza en 7–9 s y, a los 14 s, ya ha salido por el sur.
 */
export const CROSSING_PASS: Pass = { from: -6.35, to: 7.65 }

/**
 * Tras cruzar el encuadre, la línea corre, ya fuera de él y sin verse, hasta el segundo `to` de la pasada, en
 * `frames`: deja atrás toda la caja del humo, que el 26 jul llega a 120 km al sur. Así el humo que queda se quita
 * (`smokeCleared`) sin que se vea el escalón.
 */
export const CROSSING_RUSH = { frames: FPS / 2, to: 20 }

/**
 * Un segundo de la pasada en que la línea de barrido ya ha dejado atrás todo el entorno de la escena:
 * con `scene: { pass: [[0, PASSED]], swir: [[0, 1]] }`, una diapositiva sale toda en SWIR y sin humo,
 * como lo vio el satélite (el análisis).
 */
export const PASSED = 30

/**
 * Lo rápido que sale la pasada del cierre: cinco veces la velocidad real. Luego frena hasta pararse, a
 * los 21 s. Casi la mitad de la pasada se va en el vuelo de la cámara (6 s): cuando llega, aún va a 3,6
 * veces la velocidad real.
 */
export const CLOSING_SPEEDUP = 5

/**
 * La pasada del cierre, en segundos de la órbita. Empieza sobre Marruecos, unos 750 km al sur de la
 * escena, con la Península delante de la cámara, que mira hacia atrás, y se para a unos 1100 km (sobre
 * el Atlas), cuando la Península queda en el centro de lo que se ve a la derecha del texto.
 */
export const CLOSING_PASS: Pass = { from: 112, to: 165 }

/**
 * Lo que dura el cierre: lo que tarda en pararse la pasada, que sale a `CLOSING_SPEEDUP` y frena (con
 * `out`, sale al doble de la velocidad media). Después se queda quieto durante las preguntas.
 */
export const CLOSING_FRAMES = ((2 * (CLOSING_PASS.to - CLOSING_PASS.from)) / CLOSING_SPEEDUP) * FPS

/**
 * Las claves de la pasada del cierre. De aquí salen el valor de escena `pass` de la diapositiva y
 * `closingFraming`, así que la cámara sigue al satélite exactamente.
 */
export const CLOSING_KEYS: Keys = [
  [0, CLOSING_PASS.from, 'out'],
  [CLOSING_FRAMES, CLOSING_PASS.to],
]

/**
 * El cierre: la cámara va con Sentinel-2, a unos 20 m, por delante y por encima, y mira hacia atrás y
 * hacia abajo, a la Península que deja: queda en el centro de lo que se ve a la derecha del texto, y el
 * satélite, arriba a la derecha, contra el horizonte y el espacio, sin taparla. Mira hacia atrás porque
 * el ala sale por la izquierda del satélite (el lado del Sol): así va hacia la derecha de la pantalla,
 * lejos del texto, como en el render de ESA. Lo de arriba es la vertical del lugar, así que el horizonte
 * no se tuerce. Con la focal de Sentinel-2 (24 mm), más corta que en las demás, caben la Península, el
 * satélite y el horizonte.
 */
export function closingFraming(frame: number): Framing {
  const local = satelliteAxes(animate(frame, CLOSING_KEYS))
  const position = local(19.1, -1.6, 8)
  return { position, target: local(4.8, -6, -3.7), up: position.clone().sub(EARTH_CENTER).normalize(), lens: 24 }
}
