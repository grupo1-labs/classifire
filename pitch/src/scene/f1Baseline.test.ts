import { existsSync, readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import type { Analysis } from './analysisLayers'
import { BASELINE_FILE, BASELINE_ROW, OFFICIAL_BASELINE, drawnIou } from './f1Baseline'

const repo = new URL('../../../', import.meta.url)
const read = (path: string) => JSON.parse(readFileSync(new URL(path, repo), 'utf8')) as unknown
const scene = read('pitch/public/analisis-26jul.json') as Analysis

/** Un análisis dibujado con esa área quemada, en hectáreas. */
function withBurned(value: number): Analysis {
  const area = { value, unit: 'ha', range: null, bound: null }
  return { layers: [{ kind: 'burned_area', contours: null, measures: { area, by_level: [] } }] }
}

describe('drawnIou', () => {
  const analysis = withBurned(4) // 100 píxeles de 20 m

  it('da la IoU de la fila del par cuando su área quemada es la del análisis que se pinta', () => {
    expect(drawnIou({ [BASELINE_ROW]: { iou: 0.81, area_err_pct: 2, burned_ha: 4 } }, analysis)).toBe(0.81)
  })

  it('no da cifra si no casan: un píxel de diferencia ya es otro detector u otro par', () => {
    expect(drawnIou({ [BASELINE_ROW]: { iou: 0.81, burned_ha: 4.04 } }, analysis)).toBeNull()
  })

  it('no da cifra si falta la línea base, la fila, sus cifras o el área quemada del análisis', () => {
    expect(drawnIou(undefined, analysis)).toBeNull()
    expect(drawnIou({ 'niebla-2026-08-08': { iou: 0.81, burned_ha: 4 } }, analysis)).toBeNull()
    expect(drawnIou({ [BASELINE_ROW]: { burned_ha: 4 } }, analysis)).toBeNull()
    expect(drawnIou({ [BASELINE_ROW]: { iou: 0.81 } }, analysis)).toBeNull()
    expect(drawnIou({ [BASELINE_ROW]: { iou: 0.81, burned_ha: 4 } }, { layers: [] })).toBeNull()
  })

  it('lee la línea base de los pares oficiales de la aceptación, si ya existe', () => {
    const exists = existsSync(new URL(BASELINE_FILE, repo))
    expect(OFFICIAL_BASELINE).toEqual(exists ? read(BASELINE_FILE) : undefined)
  })

  it('con el análisis de la escena: sin la línea base de los pares oficiales, sin cifra; con ella, la IoU de su fila', () => {
    if (!OFFICIAL_BASELINE) {
      expect(drawnIou(OFFICIAL_BASELINE, scene)).toBeNull()
      return
    }
    // cuando la aceptación la escriba, tiene que traer la fila del par oficial: si no, la cifra se perdería sin avisar
    const row = OFFICIAL_BASELINE[BASELINE_ROW]
    expect(row?.iou, `${BASELINE_FILE} no trae la fila ${BASELINE_ROW}: cambia BASELINE_ROW`).toBeTypeOf('number')
    // si falla tras precalcular o tras medir la línea base, la diapositiva sale sin la cifra hasta rehacer lo atrasado
    // (el precalculado del par oficial y pitch/scripts/analisis.py, o la aceptación)
    const message = `${BASELINE_ROW} de ${BASELINE_FILE} no casa con public/analisis-26jul.json: rehaz el que esté atrasado`
    expect(drawnIou(OFFICIAL_BASELINE, scene), message).toBe(row!.iou)
  })
})
