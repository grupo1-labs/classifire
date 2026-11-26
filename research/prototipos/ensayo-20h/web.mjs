// Sube un par a la web como en directo y hace las capturas del ensayo de las 20:00.
//
// Uso, con la web servida (`make demo`, o `wildfire serve --port <p>` con la web compilada):
//   node research/prototipos/ensayo-20h/web.mjs <url> <salida> <nombre> <true_color.jpg> <swir.jpg> [metros_por_pixel]
//
// Usa el playwright-core de PLAYWRIGHT (por defecto, el de ~/.showtime) y el Chromium de CHROMIUM (/usr/bin/chromium).
// Mide desde el clic en «Analizar» hasta que la cabecera dice «Incendio…» (el resultado básico) y hasta que acaban
// los extras. Deja <salida>/<nombre>-{formulario,basico,visor,sin-nivel-bajo,panel,mapa}.png y el texto del panel en <nombre>-panel.txt.
import { mkdirSync, writeFileSync } from 'node:fs'
import { homedir } from 'node:os'
import { join } from 'node:path'

const PLAYWRIGHT = process.env.PLAYWRIGHT ?? join(homedir(), '.showtime/node/node_modules/playwright-core/index.mjs')
const { chromium } = await import(PLAYWRIGHT)

const [url, salida, nombre, trueColor, swir, escala] = process.argv.slice(2)
mkdirSync(salida, { recursive: true })

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM ?? '/usr/bin/chromium' })
const page = await browser.newPage({ viewport: { width: 1600, height: 900 } })
const errores = []
page.on('pageerror', (e) => errores.push(String(e)))
page.on('console', (m) => m.type() === 'error' && errores.push(m.text()))

await page.goto(url)
await page.locator('input[type="file"]').setInputFiles([trueColor, swir])
if (escala) await page.locator('input[name="scale_m"]').fill(escala)
const fecha = await page.locator('input[name="date"]').inputValue()
await page.screenshot({ path: join(salida, `${nombre}-formulario.png`) })

const t0 = Date.now()
await page.getByRole('button', { name: 'Analizar', exact: true }).click()
await page.locator('h1', { hasText: 'Incendio' }).waitFor({ timeout: 120_000 })
const segundos = (Date.now() - t0) / 1000
// Las capas y las imágenes del visor tardan algo más en pintarse.
await page.waitForTimeout(2000)
await page.screenshot({ path: join(salida, `${nombre}-basico.png`) })
// Los extras (situar en el mapa, núcleos…) llegan después: se espera a que el comunicado deje de decir «Situando».
let segundosExtras = null
for (let i = 0; i < 120; i++) {
  const texto = await page.locator('aside').innerText()
  if (!/Situando|Midiendo/.test(texto)) {
    segundosExtras = (Date.now() - t0) / 1000
    break
  }
  await page.waitForTimeout(500)
}
await page.waitForTimeout(1500)
await page.screenshot({ path: join(salida, `${nombre}-visor.png`) })
// Con «Ocultar nivel bajo», lo que queda es el nivel alto: lo que se enseña si el bajo trae falsos positivos.
const nivelBajo = page.getByText('Ocultar nivel bajo')
if (await nivelBajo.count()) {
  await nivelBajo.first().click()
  await page.waitForTimeout(1000)
  await page.screenshot({ path: join(salida, `${nombre}-sin-nivel-bajo.png`) })
  await nivelBajo.first().click()
}
const detalle = page.getByText(/Medidas al detalle/)
if (await detalle.count()) await detalle.first().click()
await page.waitForTimeout(500)
const panel = await page.locator('aside').innerText()
writeFileSync(join(salida, `${nombre}-panel.txt`), panel)
await page.locator('aside').screenshot({ path: join(salida, `${nombre}-panel.png`) })

const mapa = page.getByRole('tab', { name: /Mapa/ })
let mapaEstado = 'sin pestaña'
if (await mapa.count()) {
  mapaEstado = (await mapa.first().isDisabled()) ? 'pestaña desactivada' : 'pestaña activa'
  if (mapaEstado === 'pestaña activa') {
    await mapa.first().click()
    await page.waitForTimeout(4000)
    await page.screenshot({ path: join(salida, `${nombre}-mapa.png`) })
  }
}

console.log(JSON.stringify({ nombre, segundos, segundosExtras, fecha, escala: escala ?? null, mapa: mapaEstado, errores }))
await browser.close()
