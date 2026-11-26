import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

import { DEFAULT_MAIN_FIRE_ONLY, DEFAULT_SWIR_COMPOSITE, computeAnalysisId } from './analysisId'

const bytes = (s: string) => new TextEncoder().encode(s).buffer as ArrayBuffer

// Los mismos valores que comprueba backend/tests/api/test_api.py con wildfire.pipeline.analysis_id
// (opciones por defecto): si cambian en un lado, el plan B deja de encontrar los precalculados.
describe('huella del par', () => {
  it('coincide con la del backend, con y sin escala', async () => {
    expect(await computeAnalysisId(bytes('abc'), bytes('defg'))).toBe('7ca97de704c0c8c5')
    expect(await computeAnalysisId(bytes('abc'), bytes('defg'), 20)).toBe('7b13608d8ecfd01b')
    expect(await computeAnalysisId(bytes('abc'), bytes('defg'), 20.5)).toBe('3a6f102d4bb2545b')
  })
})

// Los mismos vectores que backend/tests/cli/test_precompute.py: la huella cuenta todas las opciones que
// cambian la del backend, así que el plan B encuentra el par oficial aunque no vaya con las de por defecto.
describe('huella con todas las opciones', () => {
  it('"solo el incendio principal" desactivado, con todas las fuentes y la fecha', async () => {
    const options = {
      mainFireOnly: false,
      externalSources: ['previous_scene', 'basemap', 'settlements', 'reference_library', 'ems'] as const,
      date: '2026-07-24',
    }
    expect(await computeAnalysisId(bytes('abc'), bytes('defg'), 20, options)).toBe('bb8f831177ee0078')
  })

  it('otra composición SWIR', async () => {
    expect(await computeAnalysisId(bytes('abc'), bytes('defg'), undefined, { swirComposite: 'B12-B11-B04' })).toBe(
      'd4fd9d5a76fc5525',
    )
  })

  it('con las opciones por defecto escritas, la huella es la de siempre', async () => {
    const defaults = { swirComposite: 'B12-B8A-B04', mainFireOnly: true, externalSources: [] }
    expect(await computeAnalysisId(bytes('abc'), bytes('defg'), 20, defaults)).toBe('7b13608d8ecfd01b')
  })
})

it('los valores por defecto son los del formulario de la API en el contrato', () => {
  const body = JSON.parse(readFileSync('src/api/openapi.json', 'utf8')).components.schemas.Body_create_analysis
  expect(DEFAULT_SWIR_COMPOSITE).toBe(body.properties.swir_composite.default)
  expect(DEFAULT_MAIN_FIRE_ONLY).toBe(body.properties.main_fire_only.default)
})
