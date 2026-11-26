// Los FPS de cada diapositiva con la gráfica de este portátil. También lo pasa
// `make preflight`.
//
//   node scripts/fps.mjs [--size 1920x1080 | --pantalla] [--opciones msaa=0] [--json]
//
// Abre la presentación compilada (dist/, de `npm run build`) en Chrome, con la gráfica y en una ventana, y la
// recorre con AvPág, como el mando del ponente (con la app delante, la flecha es de la app). En cada diapositiva
// espera a que la cámara llegue (6 s, el fundido más largo) y cuenta los fotogramas 5 s, mientras corre su tramo.
// Dice los FPS de cada una y su peor fotograma, qué gráfica usa Chrome, y si la consola da errores o se pide algo
// fuera de local, como `npm run snap`. Chrome va sin opciones de la gráfica: si tiene la de este portátil en su
// lista de bloqueo, pinta por software, como lo haría el del ponente.
// Sale con 1 si alguna baja de 30 fps, si Chrome pinta por software o si hay errores, y con 2 si no ha podido
// recorrerla. Con --json escribe el resumen en una línea, para `make preflight`. Mientras mide, deja la ventana a
// la vista: minimizada, Chrome deja de pintar, y el recorrido para con 2 en vez de dar unos FPS que no valen.
// Con --size, la ventana es de ese tamaño y con DPR 1, sea cual sea la pantalla. Con --pantalla, la presentación va a
// pantalla completa (la tecla F, como el ponente), con la resolución y la escala de la pantalla: si escala (125 %,
// 150 %), el lienzo crece hasta 1,5 veces por lado. Así se mide el portátil como estará en la final. Dice el lienzo de
// cada diapositiva: si la gráfica no llega, la presentación lo baja a DPR 1 (App.tsx). --opciones va a la URL de la
// presentación: `msaa=0` quita el MSAA (World.tsx), para medir cuánto gana.

import { existsSync } from 'node:fs'
import { resolve } from 'node:path'
import { parseArgs } from 'node:util'
import { chromium } from 'playwright-core'
import { preview } from 'vite'

const root = resolve(import.meta.dirname, '..')
const { values } = parseArgs({
  options: {
    size: { type: 'string', default: '1920x1080' },
    pantalla: { type: 'boolean', default: false },
    opciones: { type: 'string', default: '' },
    json: { type: 'boolean', default: false },
  },
})
const [width, height] = values.size.split('x').map(Number)
const MIN_FPS = 30 // como en scripts/preflight.py
const SETTLE_MS = 6000 // el fundido más largo, el del cierre
const MEASURE_MS = 5000
// Los mismos avisos que ignora `npm run snap`: R3F 9 aún crea un THREE.Clock, que three r186 da por obsoleto.
const IGNORED = [/THREE\.Clock: This module has been deprecated/]
// Cómo se llama la gráfica cuando Chrome pinta por software: SwiftShader, Mesa en Linux y Windows sin controlador.
const SOFTWARE = /SwiftShader|llvmpipe|softpipe|software|Basic Render/i

// Los mismos Chrome que busca `npm run snap`.
const CHROMES = [
  process.env.CHROME,
  '/usr/bin/google-chrome-stable',
  '/usr/bin/google-chrome',
  '/usr/bin/chromium',
  '/usr/bin/chromium-browser',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
]

const summary = { renderer: '', software: false, size: values.pantalla ? 'pantalla completa' : values.size, canvas: '', dpr: 1, slides: [], problems: [] }
let server, browser
let error = ''
try {
  if (!existsSync(resolve(root, 'dist/index.html'))) throw new Error('No hay presentación compilada: npm run build')
  // Si no hay ninguno, el Chrome que trae Playwright, si se ha bajado.
  const executablePath = CHROMES.find((p) => p && existsSync(p)) ?? chromium.executablePath()
  if (!existsSync(executablePath)) {
    throw new Error('No encuentro Chrome ni Chromium. Instala uno o pon su ruta en CHROME=…')
  }
  server = await preview({ root, logLevel: 'error', preview: { port: 5178 } })
  // Sin cabeza no hay gráfica: Chrome pintaría por software.
  browser = await chromium.launch({ executablePath, headless: false })
  // con --pantalla, sin emular nada: la ventana y la escala son las de la pantalla
  const page = await browser.newPage(values.pantalla ? { viewport: null } : { viewport: { width, height } })
  const problem = (text) => {
    if (!summary.problems.includes(text)) summary.problems.push(text)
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

  await page.goto(`${server.resolvedUrls.local[0]}${values.opciones ? `?${values.opciones}` : ''}`)
  await page.waitForFunction(() => document.documentElement.dataset.ready === 'true', null, { timeout: 180_000 })
  if (values.pantalla) {
    // la ventana de Chrome, a pantalla completa como con F11: en GNOME (Xwayland), la F de la presentación pone la
    // página a pantalla completa pero no agranda la ventana, y el lienzo se queda en su tamaño
    const cdp = await page.context().newCDPSession(page)
    const { windowId } = await cdp.send('Browser.getWindowForTarget')
    await cdp.send('Browser.setWindowBounds', { windowId, bounds: { windowState: 'fullscreen' } })
    await page.waitForTimeout(1000)
    await page.keyboard.press('f')
    await page.waitForFunction(() => document.fullscreenElement !== null, null, { timeout: 10_000 })
    await page.waitForTimeout(1000)
    const fills = await page.evaluate(() => ({ window: `${innerWidth}x${innerHeight}`, screen: `${screen.width}x${screen.height}` }))
    if (fills.window !== fills.screen) problem(`error: la ventana no llena la pantalla (${fills.window} de ${fills.screen}): los FPS no valen`)
  }
  const canvasSize = () => page.evaluate(() => `${document.querySelector('canvas').width}x${document.querySelector('canvas').height}`)
  Object.assign(
    summary,
    await page.evaluate(() => {
      const gl = document.createElement('canvas').getContext('webgl2')
      const info = gl?.getExtension('WEBGL_debug_renderer_info')
      const canvas = document.querySelector('canvas')
      return {
        renderer: gl ? gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER) : 'sin WebGL 2',
        canvas: `${canvas.width}x${canvas.height}`,
        dpr: devicePixelRatio,
      }
    }),
  )
  summary.software = SOFTWARE.test(summary.renderer)
  const count = await page.evaluate(() => Number(document.body.innerText.match(/\d+ \/ (\d+)/)?.[1] ?? 0))
  if (!count) throw new Error('No encuentro cuántas diapositivas hay (el «1 / N» de la esquina)')
  for (let i = 1; i <= count; i++) {
    if (i > 1) await page.keyboard.press('PageDown')
    await page.waitForTimeout(SETTLE_MS)
    // Un requestAnimationFrame por fotograma pintado: los FPS y el fotograma más largo. Con la ventana oculta o
    // minimizada, Chrome deja de pintar: la medida no valdría y, sin fotogramas, no acabaría nunca.
    const { hidden, ...measured } = await page.evaluate(
      (ms) =>
        new Promise((done) => {
          const times = []
          let hidden = document.hidden
          const watch = () => (hidden ||= document.hidden)
          const finish = (result) => {
            clearTimeout(timer)
            document.removeEventListener('visibilitychange', watch)
            done(result)
          }
          const timer = setTimeout(() => finish({ hidden: true }), ms * 4)
          document.addEventListener('visibilitychange', watch)
          const tick = (t) => {
            times.push(t)
            if (t - times[0] < ms) requestAnimationFrame(tick)
            else {
              const gaps = times.slice(1).map((time, k) => time - times[k])
              finish({ fps: (gaps.length * 1000) / (t - times[0]), worstMs: Math.max(...gaps), hidden })
            }
          }
          requestAnimationFrame(tick)
        }),
      MEASURE_MS,
    )
    if (hidden) throw new Error('La ventana de Chrome se ha ocultado o no pinta: repite con la ventana a la vista')
    summary.slides.push({ id: await page.evaluate(() => location.hash.slice(1)), ...measured, canvas: await canvasSize() })
  }
} catch (e) {
  error = e.message.split('\n')[0] // Playwright añade debajo el registro de la llamada
} finally {
  await browser?.close()
  await server?.close()
}
if (error) {
  console.error(error)
  process.exit(2)
}

const failed =
  summary.software || summary.problems.some((p) => p.startsWith('error')) || summary.slides.some((s) => s.fps < MIN_FPS)
if (values.json) {
  console.log(JSON.stringify(summary))
} else {
  console.log(`Gráfica: ${summary.renderer}${summary.software ? ' (por software: los FPS no valen)' : ''}`)
  console.log(`Lienzo: ${summary.canvas} en ${values.pantalla ? '' : 'una ventana de '}${summary.size} (DPR de la página ${summary.dpr})`)
  for (const s of summary.slides) {
    const mark = s.fps < MIN_FPS ? '✗' : '✓'
    // el lienzo, solo si ha cambiado: la presentación baja a DPR 1 si la gráfica no llega
    const canvas = s.canvas === summary.canvas ? '' : `   lienzo ${s.canvas}`
    console.log(`  ${mark} ${s.id.padEnd(14)} ${s.fps.toFixed(0).padStart(3)} fps   peor fotograma ${s.worstMs.toFixed(0)} ms${canvas}`)
  }
  for (const p of summary.problems) console.log(`  ${p}`)
}
process.exit(failed ? 1 : 0)
