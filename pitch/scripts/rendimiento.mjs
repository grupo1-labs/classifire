// Lo que cuesta cada fotograma de la presentación, diapositiva a diapositiva: qué pesa y cuánto gana una optimización.
// `fps.mjs` dice si un portátil llega a 30 fps con el tope de su pantalla; este mide sin tope, así que
// da el coste aunque la gráfica vaya sobrada, y se repite igual antes y después de un cambio.
//
//   node scripts/rendimiento.mjs [--dpr 1,1.5] [--size 1920x1080] [--solo incendio,problema] [--opciones msaa=0]
//                                [--desglose] [--json medida.json]
//   node scripts/rendimiento.mjs --software [--size 960x540] …
//   node scripts/rendimiento.mjs --comparar antes.json despues.json
//   node scripts/rendimiento.mjs --diferencias .snaps/antes .snaps/despues
//
// - Compila la presentación en node_modules/.rendimiento: mide el código que hay, no un dist/ viejo.
// - Congela cada diapositiva en su parada (`?f=` y `?t=`): 8,5 s dentro de su tramo, el centro de lo que mide
//   fps.mjs, o su último fotograma si dura menos. En la clave es la línea de barrido en el centro, con medio humo. Con
//   `?f=` la app no se carga detrás: la transición sale como el análisis, y lo que la app quita mientras va oculta no
//   cuenta (fps.mjs sí lo ve, con `make demo`).
// - Chrome va sin ventana, con la gráfica (`--enable-gpu`) y sin tope de fps (`--disable-frame-rate-limit
//   --disable-gpu-vsync`), una vez por cada DPR de `--dpr`: con la pantalla escalada, el lienzo crece hasta 1,5 veces
//   por lado. Con `dpr=fijo` en la URL, la presentación no lo baja aunque la gráfica no llegue (App.tsx). Con
//   `--software` va por SwiftShader, con el tope de fps: pinta en la CPU y tarda en proporción a lo que pinta, como una
//   gráfica lenta. Por defecto, a 960 × 540: a 1920 × 1080, un fotograma con humo pasa del minuto.
// - De cada diapositiva da lo que tarda cada fotograma sin tope (la mediana de la media de cada ventana de 1 s) y su
//   JavaScript, y, en otra pasada, la mediana del tiempo de GPU de cada fotograma (`EXT_disjoint_timer_query_webgl2`):
//   esperar esos tiempos encadena la CPU con la GPU, y en la misma pasada el intervalo saldría el doble. Por software,
//   solo el tiempo de GPU, que es lo que tarda SwiftShader en pintar.
// - Con `--desglose`, además, el tiempo de GPU de cada pasada (la escena, el posproceso y nuestras capas de mapa) y
//   cuánto baja el de la escena al quitar cada pieza (el humo, su sombra en el suelo, las nubes…): lo que pesa cada
//   una. No toca la presentación: se cuelga de `__THREE_DEVTOOLS__`, que three avisa al crear el renderer y cada escena.
// - `--opciones` va a la URL de cada diapositiva: `msaa=0` quita el MSAA (World.tsx), para medir cuánto gana.
// - `--json` guarda la medida y `--comparar` pone dos lado a lado. `--diferencias` compara las capturas de
//   `npm run snap` de dos carpetas: la diferencia media por píxel de cada par y su mapa de diferencias, en
//   <después>/diferencias/.
//
// Sale con 1 si la consola da errores o se pide algo fuera de local (o, con --diferencias, si falta una captura en una
// de las carpetas), y con 2 si no ha podido medir.

import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { parseArgs } from 'node:util'
import { chromium } from 'playwright-core'
import { build, createServer, preview } from 'vite'

const root = resolve(import.meta.dirname, '..')
const { values, positionals } = parseArgs({
  allowPositionals: true,
  options: {
    size: { type: 'string' },
    dpr: { type: 'string', default: '1,1.5' },
    software: { type: 'boolean', default: false },
    solo: { type: 'string' },
    opciones: { type: 'string', default: '' },
    desglose: { type: 'boolean', default: false },
    json: { type: 'string' },
    comparar: { type: 'boolean', default: false },
    diferencias: { type: 'boolean', default: false },
  },
})

/** La parada de cada diapositiva: a los 8,5 s de su tramo, el centro de los 5 s que mide fps.mjs tras esperar 6. */
const STOP_SECONDS = 8.5
/** El reloj de ambiente (el humo, las nubes), congelado en el mismo segundo en todas. */
const AMBIENT_SECONDS = 30
// Con la gráfica, cientos de fotogramas en 4 s, en ventanas de 1 s: en menos, Chrome aún deja a JavaScript adelantarse
// a la GPU y el intervalo sale corto. Tras cargar se espera más: la gráfica aún sube texturas y monta mipmaps unos
// segundos. Por software, cada fotograma tarda segundos, y solo vale el tiempo de GPU: con tan pocos fotogramas, Chrome
// aún no frena a JavaScript por la cola de la GPU, y el intervalo saldría de lo que tarda en encargarlos.
const GPU = { interval: true, loadWarmMs: 3000, warmMs: 600, measureMs: 4000, windowMs: 1000, minFrames: 20, maxFrames: 8000, settleMs: 1000 }
const SOFTWARE = { interval: false, loadWarmMs: 0, warmMs: 0, measureMs: 0, windowMs: 0, minFrames: 3, maxFrames: 3, settleMs: 30_000 }
/** Si la GPU no da ningún tiempo (un salto de su reloj, `GPU_DISJOINT_EXT`), se repite la medida, hasta estas veces. */
const RETRIES = 2
// Los mismos avisos que ignora `npm run snap`: R3F 9 aún crea un THREE.Clock, que three r186 da por obsoleto.
const IGNORED = [/THREE\.Clock: This module has been deprecated/]
const SOFTWARE_RENDERER = /SwiftShader|llvmpipe|softpipe|software|Basic Render/i

const CHROMES = [
  process.env.CHROME,
  '/usr/bin/google-chrome-stable',
  '/usr/bin/google-chrome',
  '/usr/bin/chromium',
  '/usr/bin/chromium-browser',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
]

const ms = (x) => (x === null || x === undefined ? '—' : x < 10 ? x.toFixed(2) : x.toFixed(1))

if (values.comparar) process.exit(compare(positionals))
if (values.diferencias) process.exit(await differences(positionals))
process.exit(await measure())

/**
 * Lo que se inyecta en la página antes de que cargue: el cronómetro de cada fotograma (el JavaScript de cada
 * `requestAnimationFrame` y la GPU de cada `render()` del renderer) y las piezas de la escena que se pueden quitar.
 * Va entero en la página: no puede usar nada de fuera de la función.
 */
function instrument() {
  const raf = window.requestAnimationFrame.bind(window)
  const state = { recording: false, queries: false, renderer: null, scenes: [], timer: false, cpu: new Map(), gpu: [], pending: [], undo: [] }
  state.collect = () => {}
  window.__rendimiento = state

  // three avisa aquí al crear el renderer y cada escena (es el gancho de las three devtools)
  const devtools = new EventTarget()
  devtools.addEventListener('observe', ({ detail }) => {
    if (detail.isScene) state.scenes.push(detail)
    else if (detail.isWebGLRenderer && !state.renderer) wrapRenderer(detail)
  })
  window.__THREE_DEVTOOLS__ = devtools

  // el JavaScript de cada fotograma: todas las llamadas de requestAnimationFrame de ese fotograma (misma marca de tiempo)
  window.requestAnimationFrame = (callback) =>
    raf((t) => {
      const start = performance.now()
      try {
        callback(t)
      } finally {
        if (state.recording) state.cpu.set(t, (state.cpu.get(t) ?? 0) + performance.now() - start)
      }
    })

  function wrapRenderer(renderer) {
    state.renderer = renderer
    const gl = renderer.getContext()
    const ext = gl.getExtension('EXT_disjoint_timer_query_webgl2')
    state.timer = Boolean(ext)
    if (!ext) return
    const render = renderer.render
    let active = false
    // La escena es la que lleva la bruma (Haze); las capas de mapa (el Hud de MapLayers), una escena con varias
    // mallas; y el posproceso, las de una sola malla que pinta toda la pantalla.
    const label = (scene) => (scene.fog ? 'escena' : scene.children.length > 1 ? 'capas' : 'posproceso')
    renderer.render = function (scene, camera) {
      if (!state.queries || active) return render.call(this, scene, camera)
      const query = gl.createQuery()
      active = true
      gl.beginQuery(ext.TIME_ELAPSED_EXT, query)
      try {
        return render.call(this, scene, camera)
      } finally {
        gl.endQuery(ext.TIME_ELAPSED_EXT)
        active = false
        state.pending.push({ frame: document.timeline.currentTime, label: label(scene), query })
      }
    }
    // los resultados llegan unos fotogramas después; con un salto de reloj de la GPU (disjoint) no valen
    state.collect = () => {
      const disjoint = gl.getParameter(ext.GPU_DISJOINT_EXT)
      state.pending = state.pending.filter(({ frame, label, query }) => {
        if (!gl.getQueryParameter(query, gl.QUERY_RESULT_AVAILABLE)) return true
        if (!disjoint) state.gpu.push({ frame, label, ms: gl.getQueryParameter(query, gl.QUERY_RESULT) / 1e6 })
        gl.deleteQuery(query)
        return false
      })
    }
  }

  /** Cuenta fotogramas sin medir: para que la escena se asiente tras un cambio. */
  state.wait = (ms, frames) =>
    new Promise((done) => {
      let first = null
      let count = 0
      const tick = (t) => {
        first ??= t
        count += 1
        if (t - first < ms || count < frames) raf(tick)
        else done()
      }
      raf(tick)
    })

  /**
   * Mide `measureMs` (al menos `minFrames` y como mucho `maxFrames` fotogramas) y da las medianas. Con `queries`, el
   * tiempo de GPU de cada pasada; sin ellas, lo que tarda cada fotograma.
   */
  state.measure = ({ measureMs, windowMs, minFrames, maxFrames, settleMs }, queries) =>
    new Promise((done) => {
      state.cpu.clear()
      state.gpu = []
      state.recording = true
      state.queries = queries
      const stamps = []
      const tick = (t) => {
        stamps.push(t)
        state.collect()
        const more = stamps.length < minFrames + 1 || (t - stamps[0] < measureMs && stamps.length < maxFrames + 1)
        if (more) return raf(tick)
        state.recording = state.queries = false
        const end = performance.now()
        const settle = () => {
          state.collect()
          if (state.pending.length > 0 && performance.now() - end < settleMs) raf(settle)
          else done(summary(stamps, windowMs))
        }
        raf(settle)
      }
      raf(tick)
    })

  function summary(stamps, windowMs) {
    const gaps = stamps.slice(1).map((t, k) => t - stamps[k])
    // Lo que tarda un fotograma es la media de cada ventana (sin tope, Chrome encola varios seguidos y luego espera a
    // la GPU: la mediana de los intervalos engañaría), y la mediana de las ventanas: un tropiezo no la mueve.
    const windows = []
    let sum = 0
    let count = 0
    for (const gap of gaps) {
      sum += gap
      count += 1
      if (sum >= windowMs) {
        windows.push(sum / count)
        sum = count = 0
      }
    }
    const frames = new Map()
    for (const { frame, label, ms } of state.gpu) {
      const f = frames.get(frame) ?? {}
      f[label] = (f[label] ?? 0) + ms
      frames.set(frame, f)
    }
    // solo los fotogramas con su pasada de la escena: si la GPU ha descartado esa consulta, el total no valdría
    const perFrame = [...frames.values()].filter((f) => f.escena !== undefined)
    const med = (xs) => {
      if (xs.length === 0) return null
      const s = [...xs].sort((a, b) => a - b)
      const m = s.length >> 1
      return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2
    }
    const passes = {}
    for (const label of ['escena', 'posproceso', 'capas']) passes[label] = med(perFrame.map((f) => f[label] ?? 0))
    return {
      frames: gaps.length,
      frameMs: med(windows),
      gpuMs: med(perFrame.map((f) => Object.values(f).reduce((a, b) => a + b, 0))),
      passes: perFrame.length ? passes : null,
      cpuMs: med([...state.cpu.values()]),
    }
  }

  // Las piezas que quita `--desglose`, en el orden en que salen. Las mallas se reconocen por lo que llevan sus materiales
  // (la versión compilada no conserva los nombres) y se sacan de la capa que pinta la cámara: las diapositivas tocan
  // `visible`, no esto. La sombra del humo no es una malla: el suelo deja de mirar el humo hacia el Sol.
  const mainScene = () => state.scenes.find((s) => s.fog)
  const groundKey = (o) => (o.material && Object.hasOwn(o.material, 'customProgramCacheKey') ? o.material.customProgramCacheKey() : '')
  const imageOf = (o) => o.material?.map?.image?.src ?? ''
  const hide = (match) => () => {
    const found = []
    mainScene().traverse((o) => {
      if (match(o)) found.push(o)
    })
    for (const object of found) {
      object.traverse((o) => {
        const mask = o.layers.mask
        o.layers.set(31)
        state.undo.push(() => (o.layers.mask = mask))
      })
    }
    return found.length
  }
  const withoutSmokeShadow = () => {
    // su uniform `uSmokeLeft`, solo en los materiales del suelo (el humo lo comparte), a 0
    let found = 0
    mainScene().traverse((o) => {
      const uniforms = groundKey(o).startsWith('ground-smoke') && state.renderer.properties.get(o.material).uniforms
      if (!uniforms?.uSmokeLeft) return
      const shared = uniforms.uSmokeLeft
      uniforms.uSmokeLeft = { value: 0 }
      state.undo.push(() => (uniforms.uSmokeLeft = shared))
      found += 1
    })
    return found
  }
  const pieces = {
    humo: hide((o) => Boolean(o.material?.uniforms?.uWorley)),
    'sombra del humo': withoutSmokeShadow,
    escena: hide((o) => groundKey(o).startsWith('ground-smoke-flames-swir')),
    'parche oeste': hide((o) => groundKey(o) === 'ground-smoke'),
    entorno: hide((o) => groundKey(o) === 'ground-smoke-swir'),
    globo: hide((o) => /\/textures\/(tierra|iberia)\.jpg$/.test(imageOf(o))),
    nubes: hide((o) => Boolean(o.material?.uniforms?.uClear)),
    atmósfera: hide((o) => o.material?.uniforms?.uRim?.value === 1),
    cielo: hide((o) => o.isPoints || Boolean(o.material?.uniforms?.uSceneToSky)),
    satélite: hide((o) => o.parent === mainScene() && Boolean(o.getObjectByName('ala'))),
  }
  state.pieces = Object.keys(pieces)
  /** Quita una pieza; dice cuántas cosas ha quitado (0: no está en esta escena). */
  state.remove = (piece) => pieces[piece]()
  state.restore = () => {
    for (const undo of state.undo.splice(0).reverse()) undo()
  }
}

async function measure() {
  const dprs = values.software ? [1] : values.dpr.split(',').map(Number)
  const size = values.size ?? (values.software ? '960x540' : '1920x1080')
  const [width, height] = size.split('x').map(Number)
  const timing = values.software ? SOFTWARE : GPU
  const executablePath = CHROMES.find((p) => p && existsSync(p)) ?? chromium.executablePath()
  if (!existsSync(executablePath)) {
    console.error('No encuentro Chrome ni Chromium. Instala uno o pon su ruta en CHROME=…')
    return 2
  }

  // Las diapositivas y sus tramos, del mismo sitio que la presentación, como `npm run pdf`.
  const vite = await createServer({ root, logLevel: 'error', server: { middlewareMode: true }, appType: 'custom' })
  const { slides } = await vite.ssrLoadModule('/src/slides.tsx')
  const { FPS } = await vite.ssrLoadModule('/src/deck/timeline.ts')
  await vite.close()
  const only = values.solo?.split(',')
  const stops = slides
    .filter((s) => !only || only.includes(s.id))
    .map(({ id, frames }) => ({ id, frame: Math.min(frames[1], frames[0] + Math.round(STOP_SECONDS * FPS)) }))
  if (stops.length === 0) {
    console.error(`No hay ninguna diapositiva ${values.solo}: son ${slides.map((s) => s.id).join(', ')}`)
    return 2
  }

  const outDir = resolve(root, 'node_modules/.rendimiento')
  const query = `t=${AMBIENT_SECONDS}&dpr=fijo${values.opciones ? `&${values.opciones}` : ''}`
  const result = { size, software: values.software, options: values.opciones, runs: [] }
  const problems = []
  let server, browser
  try {
    await build({ root, logLevel: 'error', build: { outDir, emptyOutDir: true } })
    server = await preview({ root, logLevel: 'error', build: { outDir }, preview: { port: 5177, strictPort: false } })
    const base = server.resolvedUrls.local[0]
    // Sin ventana también con la gráfica: con una ventana, el gestor de ventanas marca el ritmo (Wayland la deja a
    // 60 Hz con fotogramas pesados, y una ventana que no cabe en la pantalla deja de pintar). Por software, con el tope:
    // sin él, Chrome encola fotogramas que la CPU tarda segundos en pintar.
    browser = await chromium.launch({
      executablePath,
      args: [
        '--ignore-gpu-blocklist',
        ...(values.software
          ? ['--use-angle=swiftshader', '--enable-unsafe-swiftshader']
          : ['--enable-gpu', '--disable-frame-rate-limit', '--disable-gpu-vsync']),
      ],
    })
    for (const dpr of dprs) {
      const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: dpr })
      context.setDefaultTimeout(values.software ? 600_000 : 180_000)
      await context.addInitScript(instrument)
      const page = await context.newPage()
      const problem = (text) => {
        if (!problems.includes(text)) problems.push(text)
      }
      page.on('console', (msg) => {
        const relevant = (msg.type() === 'error' || msg.type() === 'warning') && !IGNORED.some((re) => re.test(msg.text()))
        if (relevant) problem(`${msg.type()}: ${msg.text()}`)
      })
      page.on('pageerror', (err) => problem(`error: ${err.message}`))
      page.on('request', (req) => {
        const url = new URL(req.url())
        const local = ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname)
        if (/^(https?|wss?):$/.test(url.protocol) && !local) problem(`error: petición fuera de local: ${req.url()}`)
      })

      const run = { dpr, renderer: '', canvas: '', timer: false, slides: [] }
      result.runs.push(run)
      for (const { id, frame } of stops) {
        // una carga por diapositiva, como `npm run snap`: el fotograma va en la URL y cambiar el hash no recargaría
        await page.goto('about:blank')
        await page.goto(`${base}?f=${frame}&${query}#${id}`)
        await page.waitForFunction(() => document.documentElement.dataset.ready === 'true')
        Object.assign(
          run,
          await page.evaluate(() => {
            const { renderer, timer } = window.__rendimiento
            const gl = renderer.getContext()
            const info = gl.getExtension('WEBGL_debug_renderer_info')
            return {
              renderer: gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER),
              canvas: `${gl.drawingBufferWidth}x${gl.drawingBufferHeight}`,
              timer,
            }
          }),
        )
        if (!values.software && SOFTWARE_RENDERER.test(run.renderer)) {
          throw new Error(`Chrome pinta por software (${run.renderer}): con la gráfica no se puede medir aquí`)
        }
        const shown = await page.evaluate(() => decodeURIComponent(location.hash.slice(1)))
        if (shown !== id) throw new Error(`No existe la diapositiva '${id}' (se ve '${shown}')`)
        await page.evaluate(({ loadWarmMs }) => window.__rendimiento.wait(loadWarmMs, 3), timing)
        const entry = { id, frame, canvas: run.canvas, ...(await measureNow(page, run.timer, timing)) }
        if (values.desglose) {
          entry.pieces = {}
          for (const piece of await page.evaluate(() => window.__rendimiento.pieces)) {
            const found = await page.evaluate((p) => window.__rendimiento.remove(p), piece)
            if (found > 0) {
              await page.evaluate(({ warmMs }) => window.__rendimiento.wait(warmMs, 3), timing)
              const { gpuMs, passes } = await measureGpu(page, run.timer, timing)
              entry.pieces[piece] = { gpuMs, passes }
            }
            await page.evaluate(() => window.__rendimiento.restore())
          }
        }
        run.slides.push(entry)
        printSlide(entry, values.desglose)
      }
      await context.close()
      printRun(run)
    }
  } catch (e) {
    console.error(e.message.split('\n')[0]) // Playwright añade debajo el registro de la llamada
    return 2
  } finally {
    // aunque uno falle, que se cierre el otro
    await browser?.close().catch(() => {})
    await server?.close().catch(() => {})
  }
  result.problems = problems
  if (values.json) writeFileSync(values.json, JSON.stringify(result, null, 1))
  for (const p of problems) console.log(`  ${p}`)
  return problems.some((p) => p.startsWith('error')) ? 1 : 0
}

/**
 * Una medida en la página tal como está: el tiempo de GPU de cada pasada, con consultas de tiempo (`measureGpu`), y
 * luego, sin ellas, lo que tarda cada fotograma y su JavaScript. Por software, solo lo primero.
 */
async function measureNow(page, timer, timing) {
  const gpu = await measureGpu(page, timer, timing)
  if (!timing.interval) return { frames: gpu.frames, frameMs: null, cpuMs: gpu.cpuMs, gpuMs: gpu.gpuMs, passes: gpu.passes }
  const { frames, frameMs, cpuMs } = await page.evaluate((t) => window.__rendimiento.measure(t, false), timing)
  return { frames, frameMs, cpuMs, gpuMs: gpu.gpuMs, passes: gpu.passes }
}

/** El tiempo de GPU de cada pasada; se repite si la GPU no ha dado ninguno (un salto de su reloj). */
async function measureGpu(page, timer, timing) {
  let gpu = { frames: 0, cpuMs: null, gpuMs: null, passes: null }
  for (let attempt = 0; timer && attempt <= RETRIES && gpu.gpuMs === null; attempt++) {
    gpu = await page.evaluate((t) => window.__rendimiento.measure(t, true), timing)
  }
  return gpu
}

/** Una línea por diapositiva mientras mide: así se ve que avanza. */
function printSlide(s, breakdown) {
  console.log(`${s.id.padEnd(13)} ${ms(s.frameMs).padStart(6)} ms/fotograma   GPU ${ms(s.gpuMs).padStart(6)} ms   JS ${ms(s.cpuMs).padStart(5)} ms   (${s.frames} fotogramas, lienzo ${s.canvas})`)
  if (!breakdown) return
  if (s.passes) console.log(`${''.padEnd(13)} pasadas de GPU: escena ${ms(s.passes.escena)} · posproceso ${ms(s.passes.posproceso)} · capas ${ms(s.passes.capas)} ms`)
  for (const [piece, w] of Object.entries(s.pieces ?? {})) {
    const saved = s.passes && w.passes ? s.passes.escena - w.passes.escena : null
    const delta = saved === null ? '' : `${saved >= 0 ? '−' : '+'}${ms(Math.abs(saved))} ms`
    console.log(`${''.padEnd(13)}   sin ${piece.padEnd(16)} escena ${ms(w.passes?.escena).padStart(6)} ms   (${delta})`)
  }
}

/** La tabla de una ejecución, al terminarla. */
function printRun(run) {
  console.log(`\nGráfica: ${run.renderer} · lienzo ${run.canvas} (DPR ${run.dpr})${run.timer ? '' : ' · sin tiempo de GPU'}${values.opciones ? ` · ${values.opciones}` : ''}`)
  console.log('| Diapositiva | ms/fotograma | fps sin tope | GPU ms | JS ms |')
  console.log('|---|---:|---:|---:|---:|')
  for (const s of run.slides) {
    console.log(`| ${s.id} | ${ms(s.frameMs)} | ${s.frameMs ? (1000 / s.frameMs).toFixed(0) : '—'} | ${ms(s.gpuMs)} | ${ms(s.cpuMs)} |`)
  }
  console.log('')
}

/** Dos medidas de `--json`, lado a lado: el coste por fotograma y el de GPU, antes y después. */
function compare([before, after]) {
  if (!before || !after) {
    console.error('Uso: node scripts/rendimiento.mjs --comparar antes.json despues.json')
    return 2
  }
  const [a, b] = [before, after].map((f) => JSON.parse(readFileSync(f, 'utf8')))
  const change = (x, y) => (x && y ? `${(((y - x) / x) * 100).toFixed(0)} %` : '—')
  for (const runB of b.runs) {
    const runA = a.runs.find((r) => r.dpr === runB.dpr)
    if (!runA) continue
    console.log(`\n${b.software ? 'SwiftShader' : runB.renderer}, ${runB.canvas} (DPR ${runB.dpr})`)
    console.log('| Diapositiva | ms/fotograma antes → después | cambio | GPU ms antes → después | cambio |')
    console.log('|---|---:|---:|---:|---:|')
    for (const s of runB.slides) {
      const r = runA.slides.find((x) => x.id === s.id)
      if (!r) continue
      console.log(`| ${s.id} | ${ms(r.frameMs)} → ${ms(s.frameMs)} | ${change(r.frameMs, s.frameMs)} | ${ms(r.gpuMs)} → ${ms(s.gpuMs)} | ${change(r.gpuMs, s.gpuMs)} |`)
    }
  }
  return 0
}

/**
 * Las capturas de dos carpetas, par a par (mismo nombre): la diferencia media por píxel y canal (0–255), la mayor, y
 * qué parte de los píxeles cambia en más de 8 niveles. El mapa de diferencias (×8, en gris) va a <después>/diferencias/.
 * Lo calcula Chrome, sin dependencias nuevas. Una captura que solo está en una de las dos carpetas sale como error.
 */
async function differences([beforeDir, afterDir]) {
  if (!beforeDir || !afterDir) {
    console.error('Uso: node scripts/rendimiento.mjs --diferencias <antes> <después>')
    return 2
  }
  const pngs = (dir) => readdirSync(dir).filter((n) => n.endsWith('.png'))
  const names = pngs(beforeDir).filter((n) => existsSync(join(afterDir, n)))
  const alone = [...pngs(beforeDir), ...pngs(afterDir)].filter((n) => !names.includes(n))
  if (names.length === 0) {
    console.error(`No hay capturas con el mismo nombre en ${beforeDir} y ${afterDir}`)
    return 2
  }
  const mapDir = join(afterDir, 'diferencias')
  mkdirSync(mapDir, { recursive: true })
  const executablePath = CHROMES.find((p) => p && existsSync(p)) ?? chromium.executablePath()
  const browser = await chromium.launch({ executablePath })
  try {
    const page = await browser.newPage()
    console.log('| Captura | diferencia media | mayor | píxeles con más de 8 |')
    console.log('|---|---:|---:|---:|')
    for (const name of names) {
      const [a, b] = [beforeDir, afterDir].map((d) => `data:image/png;base64,${readFileSync(join(d, name)).toString('base64')}`)
      const r = await page.evaluate(
        async ([a, b]) => {
          const load = async (src) => {
            const img = new Image()
            img.src = src
            await img.decode()
            const canvas = document.createElement('canvas')
            canvas.width = img.width
            canvas.height = img.height
            const ctx = canvas.getContext('2d')
            ctx.drawImage(img, 0, 0)
            return ctx.getImageData(0, 0, img.width, img.height)
          }
          const [x, y] = await Promise.all([load(a), load(b)])
          if (x.width !== y.width || x.height !== y.height) return { error: `tamaños distintos (${x.width}x${x.height} y ${y.width}x${y.height})` }
          const map = new ImageData(x.width, x.height)
          let sum = 0
          let max = 0
          let changed = 0
          for (let i = 0; i < x.data.length; i += 4) {
            let worst = 0
            for (let c = 0; c < 3; c++) {
              const d = Math.abs(x.data[i + c] - y.data[i + c])
              sum += d
              worst = Math.max(worst, d)
            }
            max = Math.max(max, worst)
            if (worst > 8) changed += 1
            map.data[i] = map.data[i + 1] = map.data[i + 2] = Math.min(255, worst * 8)
            map.data[i + 3] = 255
          }
          const canvas = document.createElement('canvas')
          canvas.width = x.width
          canvas.height = x.height
          canvas.getContext('2d').putImageData(map, 0, 0)
          const pixels = x.width * x.height
          return { mean: sum / (3 * pixels), max, changed: changed / pixels, png: canvas.toDataURL('image/png').split(',')[1] }
        },
        [a, b],
      )
      if (r.error) {
        console.log(`| ${name} | ${r.error} | | |`)
        continue
      }
      writeFileSync(join(mapDir, name), Buffer.from(r.png, 'base64'))
      console.log(`| ${name} | ${r.mean.toFixed(3)} | ${r.max} | ${(r.changed * 100).toFixed(2)} % |`)
    }
    console.log(`\nMapas de diferencias: ${mapDir}`)
    for (const name of alone) console.log(`error: ${name} solo está en una de las dos carpetas`)
  } finally {
    await browser.close()
  }
  return alone.length > 0 ? 1 : 0
}
