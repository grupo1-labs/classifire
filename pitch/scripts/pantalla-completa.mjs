// Pone a pantalla completa, como F11, la ventana de un Chrome abierto con --remote-debugging-port. Lo usa
// scripts/presentar.sh (`make pitch-final`): en GNOME, ni --start-fullscreen ni la F de la presentación agrandan la
// ventana, y pedírselo a Chrome por el protocolo de DevTools con la ventana ya abierta sí (como hace fps.mjs).
//
//   node scripts/pantalla-completa.mjs <puerto> <url de la presentación>
//
// Espera a que Chrome abra la presentación y a que esta acabe de cargar (`data-ready`): pedido antes, mientras Chrome
// y GNOME colocan la ventana, se pierde (llega a llenar la pantalla y vuelve a su tamaño). Lo pide hasta que la ventana
// llena la pantalla y la sigue llenando 2 s después, unas veces. Sale con 2 si no lo consigue: la presentación sigue
// abierta en su ventana, y F11 la pone a pantalla completa a mano.

const [port, url] = process.argv.slice(2)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

/** La pestaña de la presentación, cuando Chrome ya la tiene abierta. */
async function presentationTab() {
  for (let i = 0; i < 120; i++) {
    try {
      const tabs = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()
      const tab = tabs.find((t) => t.type === 'page' && t.url.startsWith(url))
      if (tab) return tab
    } catch {
      // Chrome aún no escucha
    }
    await sleep(500)
  }
  return null
}

/** Manda una orden por el WebSocket de DevTools y espera su respuesta. */
function command(ws, id, method, params = {}) {
  return new Promise((resolve, reject) => {
    const onMessage = (event) => {
      const message = JSON.parse(event.data)
      if (message.id !== id) return
      ws.removeEventListener('message', onMessage)
      if (message.error) reject(new Error(`${method}: ${message.error.message}`))
      else resolve(message.result)
    }
    ws.addEventListener('message', onMessage)
    ws.send(JSON.stringify({ id, method, params }))
  })
}

const tab = await presentationTab()
if (!tab) {
  console.error(`pantalla-completa.mjs: Chrome no ha abierto ${url} en 60 s; F11 la pone a pantalla completa a mano`)
  process.exit(2)
}
const ws = new WebSocket(tab.webSocketDebuggerUrl)
await new Promise((resolve, reject) => {
  ws.addEventListener('open', resolve, { once: true })
  ws.addEventListener('error', reject, { once: true })
})
let id = 0
const evaluate = async (expression) =>
  (await command(ws, ++id, 'Runtime.evaluate', { expression, returnByValue: true })).result.value
for (let i = 0; i < 240 && (await evaluate('document.documentElement.dataset.ready')) !== 'true'; i++) await sleep(500)
const fills = () => evaluate('innerWidth === screen.width && innerHeight === screen.height')
for (let attempt = 0; attempt < 10; attempt++) {
  const { windowId } = await command(ws, ++id, 'Browser.getWindowForTarget')
  await command(ws, ++id, 'Browser.setWindowBounds', { windowId, bounds: { windowState: 'fullscreen' } })
  await sleep(1500)
  if (!(await fills())) continue
  await sleep(2000)
  if (await fills()) {
    ws.close()
    process.exit(0)
  }
}
console.error('pantalla-completa.mjs: la ventana no llena la pantalla; F11 la pone a pantalla completa a mano')
ws.close()
process.exit(2)
