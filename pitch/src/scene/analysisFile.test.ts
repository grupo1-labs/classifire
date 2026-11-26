import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { OFFICIAL_PAIR_SLUG } from '../app/appLink'

// El análisis que pinta la escena es una copia del precalculado del par oficial, llevada a su cuadrícula por
// pitch/scripts/analisis.py: si se vuelve a precalcular y no se pasa el script, al fundirse con la app las capas y las
// cifras ya no son las mismas.

interface Copied {
  id: string
  layers: { kind: string; measures?: unknown }[]
}

const read = (path: string) => JSON.parse(readFileSync(new URL(path, import.meta.url), 'utf8')) as Copied

describe('el análisis que pinta la escena (public/analisis-26jul.json)', () => {
  it('es el precalculado del par oficial que abre la app: el mismo análisis y las mismas cifras', () => {
    const scene = read('../../public/analisis-26jul.json')
    const app = read(`../../../frontend/public/results/${OFFICIAL_PAIR_SLUG}/analysis.json`)
    const message = 'public/analisis-26jul.json está atrasado: uv run pitch/scripts/analisis.py'
    expect(scene.id, message).toBe(app.id)
    expect(scene.layers.map((l) => [l.kind, l.measures]), message).toEqual(app.layers.map((l) => [l.kind, l.measures]))
  })
})
