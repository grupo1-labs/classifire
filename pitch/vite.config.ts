/// <reference types="vitest/config" />
import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, type Connect, type Plugin, type ProxyOptions } from 'vite'

const repo = path.resolve(__dirname, '..')

/** La app de `make demo` (o `make serve`), que va detrás de la presentación en la transición. */
const APP = process.env.APP_URL ?? 'http://127.0.0.1:8000'

/**
 * La app, con el mismo origen que la presentación: `/app/` es su página y lo que pide (`/assets/`, `/api/`, `/results/`
 * y el resto de `frontend/public/`: `/capas/`, con las carreteras y el viento, `/ems/` y `/fondo/`) va a ella. Así la
 * presentación puede medir su visor y recoger el mando cuando la app está delante.
 * Las piezas compiladas de la presentación van en `/deck/` para no pisar las de la app.
 */
export const appProxy: Record<string, ProxyOptions> = {
  '^/app/': { target: APP, changeOrigin: true, rewrite: (url) => url.replace(/^\/app/, '') },
  '^/(assets|api|results|capas|ems|fondo)/': { target: APP, changeOrigin: true },
}

/**
 * `/__app-health` dice si la app está arrancada (`{"up": true}`) sin que el navegador vea un error: pedirla a
 * través del proxy con la app parada sale en la consola, y `npm run snap` y `npm run pdf` fallan con eso.
 */
function appHealth(): Plugin {
  const handler: Connect.NextHandleFunction = (_req, res) => {
    fetch(`${APP}/api/health`, { signal: AbortSignal.timeout(1500) })
      .then((r) => r.ok)
      .catch(() => false)
      .then((up) => {
        res.setHeader('Content-Type', 'application/json')
        res.setHeader('Cache-Control', 'no-store')
        res.end(JSON.stringify({ up }))
      })
  }
  return {
    name: 'app-health',
    configureServer: (server) => void server.middlewares.use('/__app-health', handler),
    configurePreviewServer: (server) => void server.middlewares.use('/__app-health', handler),
  }
}

// Puerto propio, para tener la presentación abierta a la vez que `make dev` (5173).
// La escena lee los resultados precalculados de la app (`@results`) y el QR (`@docs`) de su
// sitio, sin copiarlos: así la imagen 3D y la que enseña la app son siempre la misma. La diapositiva
// de resultados lee igual la línea base del escenario 1 (`@baselines`), de donde sale su porcentaje.
export default defineConfig({
  plugins: [react(), tailwindcss(), appHealth()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, 'src'),
      '@results': path.join(repo, 'frontend/public/results'),
      '@docs': path.join(repo, 'docs'),
      '@baselines': path.join(repo, 'backend/tests/baselines'),
    },
  },
  server: { port: 5174, fs: { allow: [repo] }, proxy: appProxy },
  preview: { port: 5174, proxy: appProxy },
  // three.js pesa ~1,3 MB y la presentación se sirve en local: no merece la pena trocearlo.
  build: { chunkSizeWarningLimit: 2000, assetsDir: 'deck' },
  test: {
    environment: 'node',
    include: ['src/**/*.test.ts'],
  },
})
