import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import type { Analysis } from './analysisLayers'
import { BURNED_LINES, KIND_COLOR } from './mapStyle'
import { burnedAreaLines } from './perimeter'
import { fromApp } from '../testing/app'

// Las líneas del área quemada son las del Visor de la app: se comparan con las capas que arma su
// `burnedAreaLayers` (frontend/src/viewer/border.ts) con el mismo análisis, el que pinta la escena.

const analysis = JSON.parse(readFileSync(new URL('../../public/analisis-26jul.json', import.meta.url), 'utf8')) as Analysis
const burned = analysis.layers.find((l) => l.kind === 'burned_area')!

/** Lo que se lee de una capa de deck.gl del visor. */
interface AppLayer {
  id: string
  props: { data: unknown; getWidth: unknown; getColor: unknown; getDashArray?: unknown }
}

/** Las capas del área quemada del visor con ese análisis, por su id, como salen al abrirlo (sin «Niveles de confianza»). */
async function viewerLines(): Promise<Record<string, AppLayer['props']>> {
  const { burnedAreaLayers } = await fromApp<{
    burnedAreaLayers: (analysis: Analysis, fill: null, view: Record<string, unknown>) => AppLayer[]
  }>('viewer/border.ts')
  const view = { burned: true, levels: false, hideLow: false, opacity: 0.8, levelsWanted: false }
  return Object.fromEntries(burnedAreaLayers(analysis, null, view).map((layer) => [layer.id, layer.props]))
}

describe('burnedAreaLines', () => {
  it('traza los mismos anillos que el visor: el perímetro del incendio y los trozos sueltos (el nivel bajo)', async () => {
    const viewer = await viewerLines()
    const { perimeter, loosePieces } = burnedAreaLines(burned)
    expect(perimeter.flat().length).toBeGreaterThan(10)
    expect(perimeter.flat()).toEqual(viewer['fire-perimeter']!.data)
    expect(loosePieces.flat()).toEqual(viewer['burned-area-loose-pieces']!.data)
  })

  it('con los grosores, los colores y el punteado del visor', async () => {
    const viewer = await viewerLines()
    expect(viewer['fire-perimeter']!.getWidth).toBe(BURNED_LINES.perimeter.width)
    expect(viewer['fire-perimeter']!.getColor).toEqual([...KIND_COLOR.burned_area, 255])
    expect(viewer['fire-perimeter-halo']!.getWidth).toBe(BURNED_LINES.perimeter.halo.width)
    expect(viewer['fire-perimeter-halo']!.getColor).toEqual(BURNED_LINES.perimeter.halo.rgba)
    expect(viewer['burned-area-loose-pieces']!.getWidth).toBe(BURNED_LINES.loosePieces.width)
    expect(viewer['burned-area-loose-pieces']!.getColor).toEqual([...KIND_COLOR.burned_area, 255])
    expect(viewer['burned-area-loose-pieces']!.getDashArray).toEqual(BURNED_LINES.loosePieces.dash)
  })

  it('sin perímetro ni nivel bajo, no traza nada', () => {
    expect(burnedAreaLines({ contours: null })).toEqual({ perimeter: [], loosePieces: [] })
  })
})
