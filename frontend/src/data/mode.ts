/** Modo estático (Vercel): la web compilada sin API, solo con galería y visor (ADR 0005).
 *  Se fija en el build con `VITE_STATIC=true` (`npm run build:static`). */
export const IS_STATIC = import.meta.env.VITE_STATIC === 'true'

/** Raíz de los resultados precalculados (frontend/public/results). */
export const RESULTS_BASE = `${import.meta.env.BASE_URL}results/`
