import { existsSync } from 'node:fs'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { DEFAULT_BLEND, type Slide } from './deck/deck'
import { framingAt, toVector } from './deck/framing'
import { sceneValue } from './deck/sceneValue'
import { FPS, blendProgress } from './deck/timeline'
import { SURROUNDINGS } from './scene/coords'
import { COVER_LAP, coverOrbitSeconds, coverSatellitePosition, coverVisibility } from './scene/coverOrbit'
import { globeFlight } from './scene/flight'
import { ANALYSIS, CLOSING_SPEEDUP, CROSSING_PASS, CROSSING_RUSH, PASSED, PENINSULA, passTrack } from './scene/framings'
import { appLink } from './app/appLink'
import { appFraming, mapCamera, mapFraming, type AppMap, type AppView } from './scene/appView'
import { partProgress } from './scene/analysisLayers'
import { GRID, pixelToScene } from './scene/emsComparison'
import { ACROSS, SWATH_WIDTH, TRACK, satellitePosition, scanAlong, swathEnds } from './scene/orbit'
import { createSweep, smokeGone } from './scene/sweep'
import { slides } from './slides'
import { FIRES_LIGHT_SECONDS } from './scene/threeFires'
import { groundCorners, onScreen } from './testing/screen'

// La pasada de Sentinel-2 en las diapositivas: el satélite, su línea de barrido y lo que ya ha visto.

function slide(id: string): Slide {
  const found = slides.find((s) => s.id === id)
  if (!found) throw new Error(`No hay diapositiva ${id}`)
  return found
}

/** Unos fotogramas repartidos por el tramo de la diapositiva. */
function framesOf(s: Slide, steps = 8): number[] {
  const [from, to] = s.frames
  return Array.from({ length: steps + 1 }, (_, i) => from + ((to - from) * i) / steps)
}

const ASPECTS = [16 / 9, 4 / 3]

describe('la portada', () => {
  it('Sentinel-2 da vueltas a la Tierra solo en ella: orbit vale 1 en la portada y 0 en las demás diapositivas', () => {
    expect(slides[0]?.id).toBe('portada')
    for (const s of slides) for (const frame of framesOf(s)) expect(sceneValue(s, 'orbit', frame), s.id).toBe(s.id === 'portada' ? 1 : 0)
  })

  it('al pasar a la siguiente, Sentinel-2 se va mientras la cámara baja: en pantalla no crece', () => {
    const [cover, next] = slides
    if (!cover || !next) throw new Error('Faltan diapositivas')
    // como CameraRig y useSceneValue: el vuelo y el fundido de `orbit` van con el blend de la diapositiva a la que se llega
    for (let second = 0; second < COVER_LAP; second += 0.5) {
      const satellite = coverSatellitePosition(coverOrbitSeconds(second * FPS))
      const from = toVector(framingAt(cover.framing, second * FPS, second).position)
      // lo que mide en pantalla: su escala entre la distancia a la cámara
      const size = (t: number) => {
        const goal = toVector(framingAt(next.framing, t * FPS, second + t).position)
        const camera = globeFlight(from, goal, blendProgress(t, next.blend ?? DEFAULT_BLEND))
        const orbit = sceneValue(next, 'orbit', t * FPS, { from: 1, elapsed: t })
        return coverVisibility(orbit) / camera.distanceTo(satellite)
      }
      for (let t = 0.1; t < 4; t += 0.1) {
        expect(size(t), `saliendo a los ${second} s, a los ${t.toFixed(1)} s`).toBeLessThan(1.1 * size(0))
      }
    }
  })
})

describe('la pasada de Sentinel-2', () => {
  it('va tras el problema: primero Sentinel-2 y luego la clave', () => {
    const ids = slides.map((s) => s.id)
    expect(ids.indexOf('sentinel')).toBe(ids.indexOf('problema') + 1)
    expect(ids.indexOf('clave')).toBe(ids.indexOf('sentinel') + 1)
  })

  it('va a velocidad real en Sentinel-2 y en el cruce de la clave: un segundo de órbita por cada segundo de diapositiva', () => {
    const crossing = passTrack(CROSSING_PASS).frames[1]
    for (const [id, end] of [
      ['sentinel', slide('sentinel').frames[1]],
      ['clave', crossing],
    ] as const) {
      const s = slide(id)
      for (let frame = 0; frame + FPS <= end; frame += FPS / 2) {
        expect(sceneValue(s, 'pass', frame + FPS) - sceneValue(s, 'pass', frame)).toBeCloseTo(1, 6)
      }
    }
  })

  it('a los PASSED s, la línea ha dejado atrás todo el entorno de la escena: lo que venga después sale ya visto', () => {
    const [west, east] = [SURROUNDINGS.center.x - SURROUNDINGS.width / 2, SURROUNDINGS.center.x + SURROUNDINGS.width / 2]
    const [south, north] = [SURROUNDINGS.center.y - SURROUNDINGS.height / 2, SURROUNDINGS.center.y + SURROUNDINGS.height / 2]
    for (const x of [west, east]) for (const y of [south, north]) expect(scanAlong(PASSED)).toBeGreaterThan(x * TRACK.x + y * TRACK.y + 10)
  })

  it('al entrar en Sentinel-2 y en el cierre, la pasada no se funde: el satélite sale ya donde lo sigue la cámara y solo va hacia delante', () => {
    for (const [before, id] of [
      ['problema', 'sentinel'],
      ['fiarse', 'cierre'],
    ] as const) {
      const s = slide(id)
      const from = sceneValue(slide(before), 'pass', slide(before).frames[1])
      let last = -Infinity
      for (let elapsed = 0; elapsed <= (s.blend ?? DEFAULT_BLEND); elapsed += 0.25) {
        const pass = sceneValue(s, 'pass', elapsed * FPS, { from, elapsed })
        expect(pass, id).toBe(sceneValue(s, 'pass', elapsed * FPS))
        expect(pass, id).toBeGreaterThan(last)
        last = pass
      }
    }
  })

  it('al volver de la clave a Sentinel-2, lo ya visto no cambia de golpe: la línea del suelo rebobina (16:9 y 4:3)', () => {
    const s = slide('sentinel')
    const key = slide('clave')
    const from = sceneValue(key, 'pass', key.frames[1])
    // el primer fotograma tras ←, a 60 fps: el barrido no corta, así que todo el encuadre de la clave sigue visto
    const elapsed = 1 / 60
    const swept = sceneValue(s, 'pass', elapsed * FPS, { from, elapsed }, { cut: false })
    for (const aspect of ASPECTS) {
      const along = groundCorners(framingAt(key.framing, 0, 0), aspect).map((c) => c.x * TRACK.x + c.y * TRACK.y)
      expect(scanAlong(swept)).toBeGreaterThan(Math.max(...along))
    }
    // el satélite, al que sigue la cámara, sí sale ya donde empieza Sentinel-2
    expect(sceneValue(s, 'pass', elapsed * FPS, { from, elapsed })).toBe(sceneValue(s, 'pass', elapsed * FPS))
  })
})

describe('el cierre', () => {
  it(`la pasada sale a ${CLOSING_SPEEDUP} veces la velocidad real y frena hasta pararse al final del tramo; después no se mueve`, () => {
    const s = slide('cierre')
    // segundos de órbita por segundo de diapositiva
    const speed = (frame: number) => (sceneValue(s, 'pass', frame + 1) - sceneValue(s, 'pass', frame)) * FPS
    expect(speed(0)).toBeCloseTo(CLOSING_SPEEDUP, 1)
    let last = Infinity
    for (const frame of framesOf(s).slice(0, -1)) {
      expect(speed(frame)).toBeLessThan(last)
      last = speed(frame)
    }
    expect(speed(s.frames[1])).toBe(0)
    expect(sceneValue(s, 'pass', 10 * 60 * FPS)).toBe(sceneValue(s, 'pass', s.frames[1]))
  })

  it('lleva el satélite a donde lo sigue la cámara (closingFraming): no se mueve en el encuadre', () => {
    const s = slide('cierre')
    const satellite = (frame: number) => onScreen(framingAt(s.framing, frame, 0), satellitePosition(sceneValue(s, 'pass', frame)))
    for (const frame of framesOf(s)) {
      expect(satellite(frame).x).toBeCloseTo(satellite(0).x, 6)
      expect(satellite(frame).y).toBeCloseTo(satellite(0).y, 6)
    }
  })
})

describe('Sentinel-2', () => {
  it('enseña el satélite a la derecha del texto y su línea de barrido entera en el suelo, en todo el tramo', () => {
    const s = slide('sentinel')
    for (const aspect of ASPECTS) {
      for (const frame of framesOf(s)) {
        const seconds = sceneValue(s, 'pass', frame)
        const framing = framingAt(s.framing, frame, 0)
        const satellite = onScreen(framing, satellitePosition(seconds), aspect)
        expect(satellite.z).toBeLessThan(1)
        expect(satellite.x).toBeGreaterThan(0.05)
        expect(satellite.x).toBeLessThan(0.8)
        expect(Math.abs(satellite.y)).toBeLessThan(0.8)
        for (const end of swathEnds(seconds)) {
          const p = onScreen(framing, end, aspect)
          expect(p.z).toBeLessThan(1)
          expect(Math.abs(p.x)).toBeLessThan(0.95)
          expect(Math.abs(p.y)).toBeLessThan(0.95)
        }
      }
    }
  })

  it('pasa sobre la Península antes de llegar al incendio: la línea aún no ha cruzado el suelo de la escena', () => {
    const s = slide('sentinel')
    for (const frame of framesOf(s)) {
      expect(sceneValue(s, 'swath', frame)).toBe(1)
      expect(sceneValue(s, 'swir', frame)).toBe(0)
      // más de 100 km al norte del centro de la escena
      expect(scanAlong(sceneValue(s, 'pass', frame))).toBeLessThan(-1000)
    }
  })
})

describe('la clave', () => {
  it('vuelve al encuadre del problema: el antes y el después en el mismo sitio', () => {
    expect(framingAt(slide('clave').framing, 0, 0)).toEqual(framingAt(slide('problema').framing, 0, 0))
  })

  it('la línea no entra antes de que llegue la cámara, pero entra en menos de un segundo; al acabar, ha salido por el sur (16:9 y 4:3)', () => {
    const s = slide('clave')
    const arrival = (s.blend ?? DEFAULT_BLEND) * FPS
    for (const aspect of ASPECTS) {
      const corners = groundCorners(framingAt(s.framing, arrival, 0), aspect)
      const along = corners.map((c) => c.x * TRACK.x + c.y * TRACK.y)
      expect(scanAlong(sceneValue(s, 'pass', arrival))).toBeLessThan(Math.min(...along))
      expect(scanAlong(sceneValue(s, 'pass', arrival + FPS))).toBeGreaterThan(Math.min(...along))
      expect(scanAlong(sceneValue(s, 'pass', s.frames[1]))).toBeGreaterThan(Math.max(...along))
      // todo el encuadre cae dentro de la franja de 290 km
      for (const c of corners) expect(Math.abs(c.x * ACROSS.x + c.y * ACROSS.y)).toBeLessThan(SWATH_WIDTH / 2)
    }
  })

  it('tras el cruce, corre fuera del encuadre hasta dejar atrás la caja del humo (CROSSING_RUSH), sin que se vea', () => {
    const s = slide('clave')
    const crossing = passTrack(CROSSING_PASS).frames[1]
    expect(s.frames[1]).toBe(crossing + CROSSING_RUSH.frames)
    for (const aspect of ASPECTS) {
      const along = groundCorners(framingAt(s.framing, crossing, 0), aspect).map((c) => c.x * TRACK.x + c.y * TRACK.y)
      // al empezar a correr, la línea ya ha salido del encuadre por el sur
      expect(scanAlong(sceneValue(s, 'pass', crossing))).toBeGreaterThan(Math.max(...along))
    }
    expect(sceneValue(s, 'pass', s.frames[1])).toBe(CROSSING_RUSH.to)
  })

  it('el humo se va con el barrido: al acabar la clave, la línea ha pasado toda su caja y smokeCleared vale 1', () => {
    const s = slide('clave')
    const [first, last] = s.frames
    expect(sceneValue(s, 'smokeCleared', first)).toBe(0)
    expect(sceneValue(s, 'smokeCleared', last)).toBe(1)
    // mientras sube, el humo que queda ya lo ha quitado la línea: el escalón no se ve
    const climb = (s.scene?.smokeCleared ?? []).find(([, value]) => value > 0)?.[0] ?? last
    const sweep = createSweep()
    sweep.uScan.value.set(TRACK.x, TRACK.y, scanAlong(sceneValue(s, 'pass', climb - 1)), 1)
    expect(smokeGone(sweep)).toBe(true)
  })

  it('pasa a SWIR lo que ya ha visto el satélite; la franja del MSI solo se ve desde el espacio', () => {
    const s = slide('clave')
    for (const frame of framesOf(s)) {
      expect(sceneValue(s, 'swir', frame)).toBe(1)
      expect(sceneValue(s, 'swath', frame)).toBe(0)
    }
  })
})

describe('el orden', () => {
  it('es el de la propuesta A: de la clave se pasa a la app, y de la app a «¿Por qué fiarse?» y al cierre', () => {
    expect(slides.map((s) => s.id)).toEqual(['portada', 'incendio', 'problema', 'sentinel', 'clave', 'transicion', 'fiarse', 'cierre'])
  })
})

describe('el problema', () => {
  it('hace las tres preguntas del cliente', () => {
    const html = renderToStaticMarkup(createElement(slide('problema').overlay!))
    for (const question of ['¿Dónde arde ahora?', '¿Cuánto ha ardido?', '¿Qué está en peligro?', 'Y hay que responder en minutos.']) {
      expect(html).toContain(question)
    }
  })
})

describe('la transición a la app', () => {
  const view: AppView = { viewport: { width: 1920, height: 1080 }, viewer: { left: 17, top: 93, width: 1534, height: 970 } }

  it('sale de la clave: va justo después, en SWIR, sin humo y con la pasada ya terminada', () => {
    const s = slide('transicion')
    for (const frame of framesOf(s)) {
      expect(sceneValue(s, 'pass', frame)).toBe(PASSED)
      expect(sceneValue(s, 'swir', frame)).toBe(1)
      expect(sceneValue(s, 'app', frame)).toBe(1)
      expect(partProgress(sceneValue(s, 'analysis', frame), 'smoke_direction')).toBe(1)
    }
  })

  it('sin la app arrancada, se queda en el análisis: la escena entera en vertical, con el norte arriba (16:9 y 4:3)', () => {
    const framing = framingAt(slide('transicion').framing, 0, 0)
    expect(framing).toEqual(ANALYSIS)
    const position = toVector(framing.position)
    expect(toVector(framing.target).sub(position).normalize().z).toBeCloseTo(-1)
    for (const aspect of ASPECTS) {
      for (const [col, row] of [[0, 0], [GRID.width, 0], [0, GRID.height], [GRID.width, GRID.height]] as const) {
        const p = onScreen(framing, pixelToScene(col, row), aspect)
        expect(Math.abs(p.x)).toBeLessThan(0.98)
        expect(Math.abs(p.y)).toBeLessThan(0.98)
        // el norte arriba: la fila 0 de la imagen queda arriba
        expect(Math.sign(p.y)).toBe(row === 0 ? 1 : -1)
      }
    }
  })

  it('con ?transicion=2d, la cámara acaba justo sobre el visor de la app', () => {
    const s = slide('transicion')
    appLink.end = '2d'
    appLink.view = view
    try {
      expect(framingAt(s.framing, 0, 0)).toEqual(appFraming(view))
    } finally {
      appLink.end = '3d'
      appLink.view = null
    }
  })

  it('acaba en la vista 3D de la app, la de por defecto: con la cámara de MapLibre, y sin la app medida, en el análisis', () => {
    const s = slide('transicion')
    const map = { left: 17, top: 238.140625, width: 1550, height: 792 }
    const app: AppMap = { viewport: { width: 1920, height: 1080 }, map, camera: mapCamera(map.height) }
    expect(appLink.end).toBe('3d')
    try {
      expect(framingAt(s.framing, 0, 0)).toEqual(ANALYSIS)
      // la medida del visor no cuenta: la transición va a la del mapa
      appLink.view = view
      expect(framingAt(s.framing, 0, 0)).toEqual(ANALYSIS)
      appLink.map = app
      expect(framingAt(s.framing, 0, 0)).toEqual(mapFraming(app))
    } finally {
      appLink.view = null
      appLink.map = null
    }
  })
})

describe('¿Por qué fiarse?', () => {
  it('AvPág desde la app la recoge: el relieve y la escena vuelven, sin capas, y la cámara sube a la Península en unos 3 s', () => {
    const s = slide('fiarse')
    for (const frame of framesOf(s)) {
      expect(sceneValue(s, 'app', frame)).toBe(0)
      expect(sceneValue(s, 'analysis', frame)).toBe(0)
      expect(sceneValue(s, 'comparison', frame)).toBe(0)
    }
    expect(framingAt(s.framing, 0, 0)).toEqual(PENINSULA)
    expect(s.blend).toBeGreaterThanOrEqual(2.5)
    expect(s.blend).toBeLessThanOrEqual(3.5)
  })

  it('las tres marcas se encienden cuando llega la cámara, una tras otra, y solo aquí', () => {
    const s = slide('fiarse')
    const arrival = ((s.hold ?? 0) + (s.blend ?? DEFAULT_BLEND)) * FPS
    // mientras vuela la cámara (desde la transición, con fires a 0), apagadas
    for (let frame = 0; frame <= arrival; frame += 6) expect(sceneValue(s, 'fires', frame, { from: 0, elapsed: frame / FPS })).toBe(0)
    expect(sceneValue(s, 'fires', arrival + 2)).toBeGreaterThan(0)
    expect(sceneValue(s, 'fires', arrival + FIRES_LIGHT_SECONDS * FPS)).toBe(1)
    expect(s.frames[1]).toBeGreaterThanOrEqual(arrival + FIRES_LIGHT_SECONDS * FPS)
    for (const other of slides.filter((x) => x.id !== 'fiarse')) {
      for (const frame of framesOf(other)) expect(sceneValue(other, 'fires', frame), other.id).toBe(0)
    }
    // al ir al cierre se apagan con su fundido
    const closing = slide('cierre')
    const blend = closing.blend ?? DEFAULT_BLEND
    expect(sceneValue(closing, 'fires', 0, { from: 1, elapsed: blend / 2 })).toBeGreaterThan(0)
    expect(sceneValue(closing, 'fires', blend * FPS, { from: 1, elapsed: blend })).toBe(0)
  })

  it('enseña «Descarta los falsos positivos» y «Se mide»; «Generaliza» ya lo dicen las marcas', () => {
    const html = renderToStaticMarkup(createElement(slide('fiarse').overlay!))
    for (const text of ['Descarta los falsos positivos', 'Se mide', '90–95 %', 'no una validación independiente', 'la misma escena']) {
      expect(html).toContain(text)
    }
    expect(html).not.toContain('Generaliza')
    for (const [, src] of html.matchAll(/src="([^"]+)"/g)) {
      expect(existsSync(new URL(`../public${src}`, import.meta.url)), src).toBe(true)
    }
    expect([...html.matchAll(/<img /g)]).toHaveLength(4)
  })
})

describe('después de la clave', () => {
  it('el humo y su sombra no vuelven: todas las diapositivas siguientes llevan smokeCleared a 1 en todo su tramo', () => {
    const after = slides.slice(slides.findIndex((s) => s.id === 'clave') + 1)
    expect(after.map((s) => s.id)).toEqual(['transicion', 'fiarse', 'cierre'])
    for (const s of after) for (const frame of framesOf(s)) expect(sceneValue(s, 'smokeCleared', frame), s.id).toBe(1)
  })

  it('y antes de la clave el humo está entero', () => {
    for (const s of slides.slice(0, slides.findIndex((x) => x.id === 'clave'))) {
      for (const frame of framesOf(s)) expect(sceneValue(s, 'smokeCleared', frame), s.id).toBe(0)
    }
  })
})
