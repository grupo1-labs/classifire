import type { Slide } from './deck/deck'
import { FPS } from './deck/timeline'
import { transitionFraming } from './app/appLink'
import { Qr } from './Qr'
import { Sentinel } from './Sentinel'
import { Trust } from './Trust'
import {
  ANALYSIS,
  CLOSING_FRAMES,
  CLOSING_KEYS,
  COVER_FRAMES,
  CROSSING_PASS,
  CROSSING_RUSH,
  FIRE_ORBIT_FRAMES,
  PASSED,
  PENINSULA,
  PROBLEM,
  SENTINEL_PASS,
  closingFraming,
  coverFraming,
  fireFraming,
  passTrack,
  sentinelFraming,
} from './scene/framings'
import { FIRES_LIGHT_SECONDS } from './scene/threeFires'

const sentinelPass = passTrack(SENTINEL_PASS)
const crossingPass = passTrack(CROSSING_PASS)
/** La clave: el cruce a velocidad real y, fuera del encuadre, la carrera hasta dejar atrás el humo (`CROSSING_RUSH`). */
const keyEnd = crossingPass.frames[1] + CROSSING_RUSH.frames

/**
 * Como mucho entran cuatro capas: el fuego activo, el área quemada, la zona potencialmente oculta y la dirección del
 * humo. Entran una a una durante el vuelo de la clave a la transición: el valor de escena `analysis` se funde de 0 a 4.
 */
const LAYERS = 4

/**
 * «¿Por qué fiarse?»: la escena espera quieta, en la cámara de la app, mientras la app se funde (1 s, el
 * `FADE` de AppFrame); después vuela a la Península en 3 s, y las tres marcas se encienden una tras otra (`fires`,
 * de 0 a 1).
 */
const PENINSULA_HOLD = 1
const PENINSULA_BLEND = 3
const FIRES_FROM = (PENINSULA_HOLD + PENINSULA_BLEND) * FPS
const FIRES_TO = FIRES_FROM + FIRES_LIGHT_SECONDS * FPS

/**
 * El logo de la app (frontend/src/shell/TopBar.tsx, `Brand`): una barra maciza y «CLASSIFIRE», todo en blanco, en
 * Barlow Semi Condensed 700, con las mismas proporciones; y el evento. En la portada y el cierre.
 */
const brand = (
  <p className="flex items-center gap-4 whitespace-nowrap">
    <span className="flex items-center gap-[0.67em] font-label text-xl font-bold tracking-[0.14em] text-[#e8eaec]">
      <i aria-hidden className="h-[1.2em] w-[0.27em] flex-none bg-current" />
      CLASSIFIRE
    </span>
    <span className="caps border-l border-rule-2 pl-4 text-ink/80">Malackathon 2026 · Reto Indra</span>
  </p>
)

// La presentación, en orden: el guion. Cada diapositiva reproduce
// un tramo (`frames`), lleva la cámara a su encuadre y pone su capa HTML encima. Para encuadrar a
// mano: tecla C, mover la cámara, tecla P y pegar aquí lo que copia.

export const slides: Slide[] = [
  {
    id: 'portada',
    frames: [0, COVER_FRAMES],
    framing: coverFraming,
    blend: 4,
    scene: { orbit: [[0, 1]] },
    overlay: () => (
      <div className="absolute inset-0 flex flex-col justify-between p-20">
        {brand}
        <div className="flex items-end justify-between">
          <div>
            <h1 className="font-label text-9xl">ClassiFire</h1>
            <p className="mt-4 max-w-2xl text-2xl text-muted">
              Detectar y caracterizar un incendio con dos imágenes de Sentinel-2
            </p>
          </div>
          <Qr />
        </div>
      </div>
    ),
  },
  {
    id: 'incendio',
    frames: [0, FIRE_ORBIT_FRAMES],
    framing: fireFraming,
    blend: 4,
    overlay: () => (
      <div className="absolute top-20 left-20 max-w-xl">
        <p className="caps text-ink/80">
          Ávila-Madrid · <span className="num">26 JUL 2026</span>
        </p>
        <h2 className="mt-3 font-label text-6xl leading-tight">El mayor incendio de la historia reciente de España</h2>
        <p className="mt-6 text-2xl">
          <span className="num text-accent">45.000–77.000 ha</span> en Madrid, Ávila y Toledo
        </p>
      </div>
    ),
  },
  {
    id: 'problema',
    frames: [0, 0],
    framing: PROBLEM,
    blend: 4,
    overlay: () => (
      <div className="absolute top-20 left-20 max-w-xl">
        <h2 className="font-label text-6xl leading-tight">Desde arriba, el humo tapa el fuego</h2>
        <ul className="mt-8 space-y-3 text-3xl">
          <li>¿Dónde arde ahora?</li>
          <li>¿Cuánto ha ardido?</li>
          <li>¿Qué está en peligro?</li>
        </ul>
        <p className="mt-8 text-xl text-ink/80">Y hay que responder en minutos.</p>
      </div>
    ),
  },
  {
    id: 'sentinel',
    frames: sentinelPass.frames,
    framing: sentinelFraming,
    blend: 4,
    scene: { pass: sentinelPass.keys, swath: [[0, 1]] },
    // la cámara sigue al satélite: aparece ya sobre el Cantábrico y no va hacia atrás en el fundido
    cut: ['pass'],
    overlay: Sentinel,
  },
  {
    id: 'clave',
    frames: [0, keyEnd],
    framing: PROBLEM,
    blend: 4,
    // el humo se va con el barrido: smokeCleared llega a 1 al final, cuando la línea ya lo ha quitado todo
    scene: {
      pass: [
        [0, CROSSING_PASS.from, 'linear'],
        [crossingPass.frames[1], CROSSING_PASS.to, 'linear'],
        [keyEnd, CROSSING_RUSH.to],
      ],
      swir: [[0, 1]],
      smokeCleared: [
        [keyEnd - 1, 0],
        [keyEnd, 1],
      ],
    },
    overlay: () => (
      <div className="absolute inset-y-0 left-0 w-1/2 bg-linear-to-r from-black/55 via-black/25 to-transparent p-20 pr-0">
        <p className="caps text-ink/80">La clave · SWIR: bandas B12, B8A y B4</p>
        <h2 className="mt-3 max-w-xl font-label text-6xl leading-tight">El infrarrojo de onda corta atraviesa el humo</h2>
        <p className="mt-6 max-w-xl text-2xl">
          Donde la True Color ve humo, el SWIR ve el suelo: el fuego activo, en{' '}
          <span className="text-[#ff7a4d]">rojo o naranja intenso</span>, y el área quemada, en granate.
        </p>
      </div>
    ),
  },
  {
    // justo tras la clave: nuestras capas entran una a una durante el vuelo, con el `blend`.
    // La escena pasa de 3D a 2D y la app real se funde encima (AppFrame): el relieve se aplana y el
    // suelo vuelve a la imagen que enseña el visor, con su cortina, justo debajo de él (con `?transicion=2d`). Por defecto
    //En cambio, acaba en la vista 3D de la app: el suelo pasa al de su mapa, con su relieve, y la
    // cámara, a la de MapLibre. Sin la app arrancada, la cámara se queda en el análisis y AppFrame lo avisa
    id: 'transicion',
    frames: [0, 0],
    framing: () => transitionFraming(ANALYSIS),
    blend: 4,
    scene: {
      pass: [[0, PASSED]],
      swir: [[0, 1]],
      smokeCleared: [[0, 1]],
      analysis: [[0, LAYERS]],
      app: [[0, 1]],
    },
  },
  {
    // AvPág desde la app la recoge y la cámara sube a la Península, a la derecha de los dos bloques; al
    // llegar, se encienden las marcas de los tres pares oficiales (scene/ThreeFires.tsx)
    id: 'fiarse',
    frames: [0, FIRES_TO],
    framing: PENINSULA,
    hold: PENINSULA_HOLD,
    blend: PENINSULA_BLEND,
    scene: {
      smokeCleared: [[0, 1]],
      fires: [
        [FIRES_FROM, 0, 'linear'],
        [FIRES_TO, 1],
      ],
    },
    overlay: Trust,
  },
  {
    id: 'cierre',
    frames: [0, CLOSING_FRAMES],
    framing: closingFraming,
    blend: 6,
    scene: { pass: CLOSING_KEYS, smokeCleared: [[0, 1]] },
    cut: ['pass'],
    overlay: () => (
      <div className="absolute inset-y-0 left-0 flex w-3/5 flex-col justify-between bg-linear-to-r from-black/60 via-black/30 to-transparent p-20">
        {brand}
        <div>
          <h2 className="font-label text-9xl">Gracias</h2>
          <p className="mt-6 text-3xl leading-snug">
            yerayperalta · juandiego-bmu
            <br />
            plc50 · r0zh
          </p>
          <p className="mt-3 max-w-xl text-xl text-ink/85">
            ClassiFire: detectar y caracterizar un incendio con dos imágenes de Sentinel-2
          </p>
        </div>
        <div className="flex items-end gap-8">
          <Qr />
          {/* en dos líneas cortas: a 16:9, mientras llega la Península, la costa de Portugal pasa justo a su derecha */}
          <p className="max-w-xs text-sm text-ink/70">
            Datos: Copernicus Sentinel-2 y
            <br />
            Copernicus EMS (Unión Europea y ESA)
          </p>
        </div>
      </div>
    ),
  },
]
