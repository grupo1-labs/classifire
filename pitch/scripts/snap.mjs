// Capturas de la presentación sin abrir ninguna ventana, para revisar lo que pinta.
//
//   npm run snap -- portada incendio problema@60
//   npm run snap -- problema~0 problema~40 --size 1920x1080
//
// Cada argumento es <diapositiva>[@fotograma][~segundos]. Con @, el tramo de la diapositiva se
// congela en ese fotograma (`?f=` en la URL); sin @, en el último, que es como se queda mientras se
// habla. Con ~, el reloj de ambiente se congela en esos segundos (`?t=`); sin ~, en el 0.
// Guarda las capturas en .snaps/ y dice dónde. Levanta su propio Vite: no hace falta `npm run dev`.
//
// Sale con error si la página escribe errores en la consola o pide algo fuera de local: la
// presentación tiene que funcionar sin conexión. WebGL va por software (SwiftShader), así que
// es lento y puede verse algo distinto que en la gráfica, pero da lo mismo en cualquier máquina.

import { existsSync, mkdirSync } from 'node:fs'
import { resolve } from 'node:path'
import { parseArgs } from 'node:util'
import { chromium } from 'playwright-core'
import { createServer } from 'vite'

const root = resolve(import.meta.dirname, '..')
const { values, positionals } = parseArgs({
  allowPositionals: true,
  options: { size: { type: 'string', default: '1280x720' } },
})
if (positionals.length === 0) {
  console.error('Uso: npm run snap -- <diapositiva>[@fotograma] … [--size 1920x1080]')
  process.exit(2)
}
const [width, height] = values.size.split('x').map(Number)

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

const server = await createServer({ root, logLevel: 'error', server: { port: 5175 } })
await server.listen()
const base = server.resolvedUrls.local[0]
const browser = await chromium.launch({
  executablePath,
  args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
})
const outDir = resolve(root, '.snaps')
mkdirSync(outDir, { recursive: true })

let failed = false
try {
  const page = await browser.newPage({ viewport: { width, height } })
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

  for (const arg of positionals) {
    const [, id, frame = 'end', seconds = '0'] = arg.match(/^([^@~]+)(?:@([^~]+))?(?:~(.+))?$/) ?? []
    problems.length = 0
    // about:blank entre capturas: cambiar solo el hash no recargaría la página. Con SwiftShader, la
    // página anterior puede tardar en soltar un fotograma pesado.
    await page.goto('about:blank', { timeout: 120_000 })
    await page.goto(`${base}?f=${frame}&t=${seconds}#${id}`)
    try {
      await page.waitForFunction(() => document.documentElement.dataset.ready === 'true', null, { timeout: 90_000 })
    } catch {
      problems.push('error: la escena no ha terminado de pintar en 90 s')
    }
    const shown = await page.evaluate(() => location.hash.slice(1))
    if (shown !== id) problems.push(`error: no existe la diapositiva '${id}' (se ve '${shown}')`)
    const path = resolve(outDir, `${id}@${frame}~${seconds}.png`)
    // Con SwiftShader, un fotograma con el humo a 1920 × 1080 puede pasar de los 30 s que espera por defecto.
    await page.screenshot({ path, timeout: 120_000 })
    console.log(path)
    for (const p of problems) console.log(`  ${p}`)
    if (problems.some((p) => p.startsWith('error'))) failed = true
  }
} finally {
  await browser.close()
  await server.close()
}
process.exit(failed ? 1 : 0)
