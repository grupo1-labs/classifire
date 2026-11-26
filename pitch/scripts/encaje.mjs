// El encaje y el color de la transición con la app real detrás: cuántos píxeles se mueve la imagen
// entre la escena y la app, y cuánto cambia el color en lo quemado y en el suelo, en cada tamaño de ventana.
//
//   make demo                                    # la app, en otra terminal (en otro puerto: APP_URL=…)
//   node scripts/encaje.mjs [--size 1920x1080] [--size 1366x768 …] [--out .snaps/encaje] [--gpu] [--2d]
//
// Por cada tamaño, en Chrome sin cabeza y por software (SwiftShader, como `npm run snap`): abre la clave, pasa a
// la transición con AvPág y espera a que la app quede delante. Captura la app y, con el iframe oculto, la escena (el
// último fotograma de PauseBehind), y apunta dónde está el visor de la app. Después, `uv run scripts/encaje.py`
// compara las dos capturas: el desfase de cada mitad (True Color y SWIR) y la diferencia de color de cada capa. Deja
// las capturas y `informe.json` en la carpeta de salida. Con la gráfica, los colores pueden variar un poco.
//
// Mide la transición de la final, la que acaba en la vista 3D de la app (`--3d` se acepta y no cambia
// nada): apunta la caja de su mapa y la cámara que se le mandó, y `encaje.py` da el desfase del suelo por zonas del
// mapa, de lo cercano a lo lejano. Para medir solo el suelo, la captura de la app va sin los rótulos de los núcleos ni
// los mandos del mapa. Con `--gpu`, Chrome usa la gráfica (`--use-angle=gl`) en vez de SwiftShader: más rápido.
// Con `--2d`, la del 05 (`?transicion=2d`), que acaba sobre el visor de la app (`.viewer`), por sus dos mitades. El par
// oficial tiene georreferencia y la app lo abre en su pestaña Mapa: sin visor delante, no hay nada que medir. Sin
// `--gpu`: en 2D la captura de la escena sale negra (la gráfica suelta el lienzo parado mientras la app lo tapa).
// Sale con 2 si la app no está arrancada o si no ha podido llegar a la app en algún tamaño.

import { spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { parseArgs } from 'node:util'
import { chromium } from 'playwright-core'
import { createServer } from 'vite'

const root = resolve(import.meta.dirname, '..')
const { values } = parseArgs({
  options: {
    size: { type: 'string', multiple: true, default: ['1920x1080'] },
    out: { type: 'string', default: resolve(root, '.snaps/encaje') },
    '2d': { type: 'boolean', default: false },
    '3d': { type: 'boolean', default: false },
    gpu: { type: 'boolean', default: false },
  },
})
const out = resolve(values.out)
const sizes = values.size
const in3d = !values['2d']
if (values.gpu && !in3d) {
  console.error('--gpu no vale con --2d: en 2D, la escena sale negra en la captura. Sin --gpu, por SwiftShader.')
  process.exit(2)
}
// Avisos de las dependencias que no nos tocan, como en `npm run snap`: R3F 9 aún crea un THREE.Clock.
const IGNORED = [/THREE\.Clock: This module has been deprecated/]
const SETTLE_MS = 4000 // lo que se deja a la app, ya cargada, antes de pasar a la transición
const VIEWER = '.viewer' // el visor de la app, sin borde (frontend/src/viewer/Viewer.tsx; AppFrame)
const MAP = '.maplibregl-canvas' // el mapa de la app en la vista 3D: su lienzo de MapLibre (AppFrame)
// Lo que la app pinta encima del suelo en su mapa y la escena no tiene: los rótulos de los núcleos y los mandos
const MAP_OVERLAYS = '.maplibregl-marker, .maplibregl-control-container { visibility: hidden !important; }'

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

// Su propio Vite, en otro puerto que `npm run dev` (5174) y `npm run snap` (5175).
const server = await createServer({ root, logLevel: 'error', server: { port: 5176, strictPort: true } })
await server.listen()
const base = server.resolvedUrls.local[0]
const health = await fetch(`${base}__app-health`).then((r) => r.json()).catch(() => ({ up: false }))
if (!health.up) {
  console.error('La app no está arrancada: `make demo` en otra terminal (si va en otro puerto, APP_URL=…).')
  await server.close()
  process.exit(2)
}

mkdirSync(out, { recursive: true })
const browser = await chromium.launch({
  executablePath,
  args: values.gpu
    ? ['--enable-gpu', '--use-angle=gl', '--ignore-gpu-blocklist']
    : ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
})
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

/** Espera a que el mapa de la app (`box`) deje de cambiar: dos capturas seguidas iguales, o 60 s. */
async function settled(page, box) {
  const clip = { x: box.left, y: box.top, width: box.width, height: box.height }
  let last = null
  for (let i = 0; i < 40; i++) {
    await sleep(1500)
    const shot = await page.screenshot({ clip })
    if (last && shot.equals(last)) return
    last = shot
  }
  console.log('  el mapa de la app no ha dejado de cambiar en 60 s')
}

const report = {}
let failed = false
try {
  for (const size of sizes) {
    const [width, height] = size.split('x').map(Number)
    const page = await browser.newPage({ viewport: { width, height } })
    const log = []
    page.on('console', (m) => {
      if ((m.type() === 'error' || m.type() === 'warning') && !IGNORED.some((re) => re.test(m.text())))
        log.push(`${m.type()}: ${m.text()}`)
    })
    page.on('pageerror', (e) => log.push(`pageerror: ${e.message}`))
    try {
      await page.goto(`${base}?transicion=${in3d ? '3d' : '2d'}#clave`)
      await page.waitForFunction(() => document.documentElement.dataset.ready === 'true', null, { timeout: 180_000 })
      await page.waitForFunction(
        (selector) => !!document.querySelector('iframe')?.contentDocument?.querySelector(selector),
        in3d ? MAP : VIEWER,
        { timeout: 120_000 },
      )
      await sleep(SETTLE_MS)
      const t0 = Date.now()
      await page.keyboard.press('PageDown')
      // La app queda delante cuando recibe el ratón (AppFrame).
      await page.waitForFunction(() => document.querySelector('iframe')?.style.pointerEvents === 'auto', null, {
        timeout: 60_000,
      })
      const frontMs = Date.now() - t0
      await sleep(2500) // el fundido de la app (1 s) y el último fotograma de la escena
      const viewer = in3d
        ? await page.evaluate(
            ({ map, overlays }) => {
              const frame = document.querySelector('iframe')
              const r = frame.contentDocument.querySelector(map).getBoundingClientRect()
              const style = frame.contentDocument.createElement('style')
              style.textContent = overlays
              frame.contentDocument.head.append(style)
              return {
                mode: '3d',
                map: { left: r.left, top: r.top, width: r.width, height: r.height },
              }
            },
            { map: MAP, overlays: MAP_OVERLAYS },
          )
        : await page.evaluate((selector) => {
            const frame = document.querySelector('iframe')
            const box = frame.contentDocument.querySelector(selector)
            const r = box.getBoundingClientRect()
            const s = getComputedStyle(box)
            const b = (side) => parseFloat(s.getPropertyValue(`border-${side}-width`))
            return {
              viewer: {
                left: r.left + b('left'),
                top: r.top + b('top'),
                width: r.width - b('left') - b('right'),
                height: r.height - b('top') - b('bottom'),
              },
            }
          }, VIEWER)
      // En 3D, la app puede contestar antes de tener el relieve de la vista (mientras llegan sus teselas, el suelo
      // sale a 0 m): se captura cuando su mapa deja de cambiar, dos capturas seguidas iguales.
      if (in3d) await settled(page, viewer.map)
      await page.screenshot({ path: resolve(out, `${size}-app.png`) })
      await page.evaluate(() => (document.querySelector('iframe').style.visibility = 'hidden'))
      await sleep(800)
      await page.screenshot({ path: resolve(out, `${size}-escena.png`) })
      report[size] = { ...viewer, frontMs, log }
      console.log(`${size}: la app, delante en ${(frontMs / 1000).toFixed(1)} s`)
      for (const line of log) console.log(`  ${line}`)
    } catch (e) {
      failed = true
      console.error(`${size}: no he podido llegar a la app (${e.message.split('\n')[0]})`)
    } finally {
      await page.close()
    }
  }
} finally {
  writeFileSync(resolve(out, 'informe.json'), JSON.stringify(report, null, 2))
  await browser.close()
  await server.close()
}

const measured = Object.keys(report)
if (measured.length > 0) {
  const uv = spawnSync('uv', ['run', resolve(root, 'scripts/encaje.py'), out, ...measured], { stdio: 'inherit' })
  if (uv.error) console.error('Para comparar las capturas hace falta uv: https://docs.astral.sh/uv/')
  if (uv.status !== 0) failed = true
}
console.log(`Capturas e informe en ${out}`)
process.exit(failed ? 2 : 0)
