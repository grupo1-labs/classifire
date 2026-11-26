// Qué deja la presentación pillada al cambiar de diapositiva: las llamadas de WebGL que bloquean (compilar
// shaders y subir texturas) que caen en cada cambio, recorriendo todas con AvPág, como el mando (con la app delante, la flecha es de la app).
//
//   node scripts/tirones.mjs [--size 1280x720]
//
// Lo esperado es que todo pase al cargar y que los cambios queden limpios. Va por SwiftShader, como
// `npm run snap`: los milisegundos no son los de la gráfica, pero lo que se compila o se sube sí.
import { existsSync } from 'node:fs'
import { resolve } from 'node:path'
import { parseArgs } from 'node:util'
import { chromium } from 'playwright-core'
import { createServer } from 'vite'

const root = resolve(import.meta.dirname, '..')
const { values } = parseArgs({ options: { size: { type: 'string', default: '1280x720' } } })
const [width, height] = values.size.split('x').map(Number)
const chrome = [process.env.CHROME, '/usr/bin/google-chrome-stable', '/usr/bin/google-chrome', '/usr/bin/chromium'].find(
  (p) => p && existsSync(p),
)
if (!chrome) {
  console.error('No encuentro Chrome ni Chromium. Pon su ruta en CHROME=…')
  process.exit(2)
}

const server = await createServer({ root, logLevel: 'error', server: { port: 5179 } })
await server.listen()
const browser = await chromium.launch({
  executablePath: chrome,
  args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
})
const page = await browser.newPage({ viewport: { width, height } })
// Antes de que cargue la página: cada llamada que bloquea queda apuntada con lo que tardó.
await page.addInitScript(() => {
  const calls = (window.__blocking = [])
  const sizes = (args) => (args[6]?.width ? `${args[6].width}×${args[6].height}` : typeof args[3] === 'number' ? `${args[3]}×${args[4]}` : '')
  for (const name of ['linkProgram', 'texImage2D', 'texSubImage2D', 'texImage3D']) {
    const original = WebGL2RenderingContext.prototype[name]
    WebGL2RenderingContext.prototype[name] = function (...args) {
      const start = performance.now()
      const result = original.apply(this, args)
      calls.push({ name, ms: performance.now() - start, size: name === 'linkProgram' ? '' : sizes(args) })
      return result
    }
  }
})

/** Las llamadas desde la última vez, por tipo, y las de más de 30 ms. */
async function report(label) {
  const calls = await page.evaluate(() => window.__blocking.splice(0))
  const programs = calls.filter((c) => c.name === 'linkProgram').length
  const uploads = calls.filter((c) => c.name !== 'linkProgram')
  const megapixels = uploads.reduce((sum, c) => sum + (c.size ? c.size.split('×').reduce((a, b) => a * b, 1) : 0), 0) / 1e6
  const slow = calls.filter((c) => c.ms > 30).map((c) => `${c.name} ${c.size} ${c.ms.toFixed(0)} ms`.replace('  ', ' '))
  const clean = programs === 0 && uploads.length === 0
  console.log(`${label.padEnd(18)} ${clean ? 'limpio' : `${programs} programas, ${uploads.length} subidas (${megapixels.toFixed(1)} Mpx)`}`)
  if (slow.length) console.log(`${''.padEnd(18)} más de 30 ms: ${slow.join(' · ')}`)
}

try {
  const slides = await (async () => {
    await page.goto(server.resolvedUrls.local[0])
    await page.waitForFunction(() => document.documentElement.dataset.ready === 'true', null, { timeout: 180_000 })
    await page.waitForTimeout(2000)
    return page.evaluate(() => Number(document.body.innerText.match(/\d+ \/ (\d+)/)?.[1] ?? 0))
  })()
  await report('al cargar')
  for (let i = 2; i <= slides; i++) {
    await page.keyboard.press('PageDown')
    await page.waitForTimeout(8000)
    await report(`→ ${await page.evaluate(() => location.hash.slice(1))}`)
  }
} finally {
  await browser.close()
  await server.close()
}
