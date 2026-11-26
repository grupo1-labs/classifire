// Para las pruebas: la app (frontend/src/), que la presentación imita en la diapositiva del análisis y en la
// transición, para comparar lo suyo con lo nuestro.

/**
 * Un módulo de la app por su ruta en frontend/src/ (`viewer/view.ts`). Va fuera del proyecto de TypeScript de la
 * presentación, así que llega sin tipos: lo que se lee de él se tipa al usarlo.
 */
export function fromApp<T>(path: string): Promise<T> {
  return import(/* @vite-ignore */ `../../../frontend/src/${path}`) as Promise<T>
}

/**
 * Las cajas del visor de la app con el estilo de mando, sin su borde, medidas en Chrome en pantallas de la
 * final: la del 16:9, la de 1366 × 768 y una de 4:3. Con la cabecera y la barra de estado, el alto no es entero.
 */
export const VIEWER_BOXES = [
  { viewport: { width: 1920, height: 1080 }, viewer: { left: 17, top: 162.140625, width: 1550, height: 867.859375 } },
  { viewport: { width: 1366, height: 768 }, viewer: { left: 17, top: 162.140625, width: 996, height: 555.859375 } },
  { viewport: { width: 1024, height: 768 }, viewer: { left: 17, top: 198.140625, width: 654, height: 519.859375 } },
]
