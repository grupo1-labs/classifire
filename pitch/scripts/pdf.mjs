// El PDF de la presentación: una página por diapositiva, en orden, a 1920 × 1080 y con su texto encima,
// y entre la transición y «¿Por qué fiarse?» una página «Demo en directo», para que el ponente sepa dónde pasar a
// la app. Si la escena 3D falla en directo, se sigue con él; además es el PDF del que hablan las bases y
// lo que se entrega si lo piden.
//
//   npm run pdf                 # por software (SwiftShader), 10–15 min
//   npm run pdf -- --gpu        # con la gráfica: mucho más rápido (en el portátil de la final, con DRI_PRIME=1)
//
// Las páginas de la demo llevan las capturas de la interfaz de docs/capturas/demo-*.png, si las hay
//El PDF es lo que se entrega, y sin ellas la demo no se vería.
//
// Deja el PDF en .snaps/ y dice dónde. Como `npm run snap`, que es el modelo: levanta su propio Vite y
// un Chrome sin ventana, congela cada diapositiva con `?f=` y sale con error si la página escribe
// errores en la consola o pide algo fuera de local. Cada diapositiva es una página cargada aparte, así
// que se captura como imagen y Chrome junta las capturas en el PDF. Al final comprueba que el PDF tiene
// una página por diapositiva más la de la demo.

import { existsSync, mkdirSync, readdirSync, readFileSync, rmSync } from 'node:fs'
import { resolve } from 'node:path'
import { chromium } from 'playwright-core'
import { createServer } from 'vite'

const root = resolve(import.meta.dirname, '..')
const [width, height] = [1920, 1080]
// La demo va justo antes de «¿Por qué fiarse?», que recoge la app.
const DEMO_BEFORE = ['fiarse']
// Con SwiftShader y la máquina cargada, un fotograma con el humo a 1920 × 1080 pasa del minuto: cargar,
// pintar, capturar y soltar la página anterior esperan hasta estos minutos.
const TIMEOUT_MIN = 5

const outDir = resolve(root, '.snaps')
const out = resolve(outDir, 'presentacion.pdf')
// Si esta ejecución se cae a medias, que no quede el PDF de la anterior como si fuera el nuevo.
rmSync(out, { force: true })

// Avisos de las dependencias que no nos tocan: R3F 9 aún crea un THREE.Clock, que three r186 da por obsoleto.
const IGNORED = [/THREE\.Clock: This module has been deprecated/]

const CHROMES = [
  process.env.CHROME,
  '/usr/bin/google-chrome-stable',
  '/usr/bin/google-chrome',
  '/usr/bin/chromium',
  '/usr/bin/chromium-browser',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
]
const executablePath = CHROMES.find((p) => p && existsSync(p))
if (!executablePath) {
  console.error('No encuentro Chrome ni Chromium. Instala uno o pon su ruta en CHROME=…')
  process.exit(2)
}

/** Una fuente de la presentación como data URI, metida en el PDF: la página de la demo no carga nada de fuera. */
const fontDataUri = (file) => `data:font/woff2;base64,${readFileSync(resolve(root, 'node_modules', file)).toString('base64')}`
// Las fuentes y el sitio de la demo, más abajo, se miran antes de las capturas, que tardan unos 10 min:
// si falta algo, se sabe al momento.
// Las de la maqueta del cliente final: Barlow Semi Condensed en los títulos y Barlow en el texto.
const LABEL = fontDataUri('@fontsource/barlow-semi-condensed/files/barlow-semi-condensed-latin-600-normal.woff2')
const SANS = fontDataUri('@fontsource/barlow/files/barlow-latin-400-normal.woff2')
const GPU = process.argv.includes('--gpu')

// Las capturas de la demo, en orden de nombre, cada una en su página y entera (sin recortar)
const shots = resolve(root, '../docs/capturas')
const DEMO_SHOTS = existsSync(shots)
  ? readdirSync(shots)
      .filter((f) => /^demo-.*\.(png|jpe?g)$/.test(f))
      .sort()
      .map((f) => {
        const type = f.endsWith('.png') ? 'png' : 'jpeg'
        return `<section class="shot"><img src="data:image/${type};base64,${readFileSync(resolve(shots, f)).toString('base64')}"></section>`
      })
  : []

// Con los colores y las letras de la presentación (src/index.css) y el tamaño de un título de diapositiva.
const DEMO_PAGE = `<section class="demo">
  <h1>Demo en directo</h1>
  <p>Ávila-Madrid, 26 jul 2026, en la herramienta: lo que ve el puesto de mando</p>
</section>`

const server = await createServer({ root, logLevel: 'error', server: { port: 5176 } })
await server.listen()
const base = server.resolvedUrls.local[0]
// Las diapositivas, del mismo sitio que la presentación: si se añade una, el PDF la lleva.
const { slides } = await server.ssrLoadModule('/src/slides.tsx')
const { FPS } = await server.ssrLoadModule('/src/deck/timeline.ts')
const ids = slides.map((s) => s.id)
const demoAt = DEMO_BEFORE.map((id) => ids.indexOf(id)).find((i) => i >= 0)
if (demoAt === undefined) {
  console.log(`error: no sé dónde va la demo: no hay ninguna diapositiva ${DEMO_BEFORE.join(' ni ')} (DEMO_BEFORE, en este script)`)
  process.exit(1)
}

const browser = await chromium.launch({
  executablePath,
  args: GPU
    ? ['--use-gl=angle', '--use-angle=gl-egl', '--enable-gpu', '--ignore-gpu-blocklist']
    : ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
})
mkdirSync(outDir, { recursive: true })

let failed = false
try {
  const context = await browser.newContext({ viewport: { width, height } })
  context.setDefaultTimeout(TIMEOUT_MIN * 60_000)
  const page = await context.newPage()
  const problems = []
  page.on('console', (msg) => {
    const relevant = (msg.type() === 'error' || msg.type() === 'warning') && !IGNORED.some((re) => re.test(msg.text()))
    if (relevant) problems.push(`${msg.type()}: ${msg.text()}`)
  })
  page.on('pageerror', (err) => problems.push(`error: ${err.message}`))
  page.on('request', (req) => {
    const url = new URL(req.url())
    const local = ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname)
    if (/^(https?|wss?):$/.test(url.protocol) && !local) problems.push(`error: petición fuera de local: ${req.url()}`)
  })

  const sections = []
  for (const { id, frames } of slides) {
    // El último fotograma, que es como se ve mientras se habla, salvo en los tramos de más de un minuto
    // (portada e incendio, de 10 min): se está en ellos mucho menos y su final ya no es eso, así que el
    // incendio va a los 30 s. La portada, en el último: ahí Sentinel-2 cruza el globo (COVER_LAP, en
    // src/scene/coverOrbit.ts), y a los 30 s va por detrás. El reloj de ambiente va con el fotograma.
    const long = id !== 'portada' && frames[1] - frames[0] > 60 * FPS
    const frame = long ? frames[0] + 30 * FPS : frames[1]
    const seconds = (frame - frames[0]) / FPS
    problems.length = 0
    const start = performance.now()
    // about:blank entre capturas: cambiar solo el hash no recargaría la página.
    await page.goto('about:blank')
    await page.goto(`${base}?f=${frame}&t=${seconds}#${id}`)
    try {
      await page.waitForFunction(() => document.documentElement.dataset.ready === 'true')
    } catch {
      problems.push(`error: la escena no ha terminado de pintar en ${TIMEOUT_MIN} min`)
    }
    // Si la presentación cambia cómo lee la diapositiva de la URL, cae en la portada: que se note aquí.
    const shown = await page.evaluate(() => decodeURIComponent(location.hash.slice(1)))
    if (shown !== id) problems.push(`error: no existe la diapositiva '${id}' (se ve '${shown}')`)
    const jpg = await page.screenshot({ type: 'jpeg', quality: 90 })
    sections.push(`<section><img src="data:image/jpeg;base64,${jpg.toString('base64')}"></section>`)
    console.log(`${id}@${frame}~${seconds} (${((performance.now() - start) / 1000).toFixed(0)} s)`)
    for (const p of problems) console.log(`  ${p}`)
    if (problems.some((p) => p.startsWith('error'))) failed = true
  }
  // La última diapositiva seguiría pintando por software mientras se monta el PDF.
  await page.close()
  sections.splice(demoAt, 0, DEMO_PAGE, ...DEMO_SHOTS)

  const doc = await context.newPage()
  await doc.setContent(`<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<title>ClassiFire · Presentación</title>
<style>
  @page { size: ${width}px ${height}px; margin: 0 }
  @font-face { font-family: 'Barlow Semi Condensed'; font-weight: 600; src: url(${LABEL}) }
  @font-face { font-family: 'Barlow'; font-weight: 400; src: url(${SANS}) }
  html, body { margin: 0; background: #000 }
  section { width: ${width}px; height: ${height}px; overflow: hidden; break-after: page }
  section:last-child { break-after: auto }
  img { display: block; width: 100%; height: 100% }
  .demo { box-sizing: border-box; display: flex; flex-direction: column; justify-content: center; padding: 120px; color: #e8eaec; background: #121417; font-family: Barlow, sans-serif }
  .demo h1 { margin: 0; font: 600 168px/1 'Barlow Semi Condensed', sans-serif; text-transform: uppercase; letter-spacing: .02em; border-left: 12px solid #2fc4cf; padding-left: 40px }
  .demo p { margin: 48px 0 0 52px; font-size: 36px; color: #9ca5ae }
  .shot { background: #0b0d0f; display: flex; align-items: center }
  .shot img { height: auto; object-fit: contain }
</style>
</head>
<body>${sections.join('')}</body>
</html>`)
  await doc.evaluate(async () => {
    await Promise.all([...document.fonts].map((f) => f.load()))
  })
  await doc.pdf({ path: out, width: `${width}px`, height: `${height}px`, printBackground: true })

  // Una página por diapositiva más la de la demo: si sobra una en blanco o falta alguna, se ve aquí.
  const count = readFileSync(out, 'latin1').match(/\/Type\s*\/Page\b/g)?.length ?? 0
  const expected = slides.length + 1 + DEMO_SHOTS.length
  if (count !== expected) {
    console.log(`error: el PDF tiene ${count} páginas y deberían ser ${expected} (${slides.length} diapositivas y la demo)`)
    failed = true
  }
  // El orden es el de las secciones, que sale de `slides` con la demo en su sitio.
  console.log(`${out}\n  ${count} páginas: ${ids.toSpliced(demoAt, 0, 'demo en directo', ...DEMO_SHOTS.map((_, i) => `captura ${i + 1}`)).join(' · ')}`)
} finally {
  await browser.close()
  await server.close()
}
if (failed) console.log('error: el PDF ha salido con errores (arriba): no lo des por bueno')
process.exit(failed ? 1 : 0)
