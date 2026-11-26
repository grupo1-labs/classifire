import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

import { EXTERNAL_SOURCES, computeAnalysisId } from '@/data/analysisId'
import type { GalleryEntry } from '@/gallery'

import { FORM_DEFAULTS, dateFromNames, declaredFields, declaredFrom, findPrecomputed, hashedOptions } from './external'

/** Nada declarado: las opciones por defecto del análisis, sin datos externos. */
const NOTHING_DECLARED = { ...FORM_DEFAULTS, externalSources: [] }

const bytes = (s: string) => new TextEncoder().encode(s).buffer as ArrayBuffer

describe('datos externos y fecha', () => {
  it('«Datos externos» empieza encendido, con todas las fuentes: los mentores los permiten (ADR 0011)', () => {
    expect(FORM_DEFAULTS.externalSources).toEqual(EXTERNAL_SOURCES)
    expect(declaredFields(FORM_DEFAULTS)).toEqual(EXTERNAL_SOURCES.map((s) => ['external_sources', s]))
  })

  it('sin nada declarado no añade campos y la huella es la de siempre', async () => {
    expect(declaredFields(NOTHING_DECLARED)).toEqual([])
    expect(await computeAnalysisId(bytes('abc'), bytes('defg'), 20, hashedOptions(NOTHING_DECLARED))).toBe(
      '7b13608d8ecfd01b',
    )
  })

  it('las fuentes van una por campo, y la fecha tal cual', () => {
    expect(declaredFields({ ...NOTHING_DECLARED, externalSources: EXTERNAL_SOURCES, date: '2026-07-24' })).toEqual([
      ['external_sources', 'reference_library'],
      ['external_sources', 'ems'],
      ['external_sources', 'basemap'],
      ['external_sources', 'settlements'],
      ['external_sources', 'previous_scene'],
      ['date', '2026-07-24'],
    ])
  })

  it('"solo el incendio principal" desactivado y otra composición van a la API', () => {
    expect(declaredFields({ ...NOTHING_DECLARED, mainFireOnly: false, swirComposite: 'B12-B11-B04' })).toEqual([
      ['swir_composite', 'B12-B11-B04'],
      ['main_fire_only', 'false'],
    ])
  })

  it('"todas" son las fuentes del contrato, en su orden: si se añade una, el plan B la sigue', () => {
    const openapi = JSON.parse(readFileSync('src/api/openapi.json', 'utf8'))
    expect(EXTERNAL_SOURCES).toEqual(openapi.components.schemas.Analysis.properties.external_sources.items.enum)
  })

  // Los mismos valores que comprueba backend/tests/api/test_extras.py: el plan B encuentra el precalculado
  // que se hizo con `--external all` y la fecha.
  it('la huella coincide con la del backend con todas las fuentes y con la fecha', async () => {
    const id = (external: boolean, date: string, scale?: number) =>
      computeAnalysisId(
        bytes('abc'),
        bytes('defg'),
        scale,
        hashedOptions({ ...NOTHING_DECLARED, externalSources: external ? EXTERNAL_SOURCES : [], date }),
      )
    expect(await id(true, '2026-07-24', 20)).toBe('d2151db297224a6d')
    expect(await id(true, '', 20)).toBe('83a53bfccef734c6')
    expect(await id(false, '2026-07-24')).toBe('40966d31fa168fff')
  })
})

describe('las opciones del par oficial', () => {
  const official: GalleryEntry = {
    slug: 'par-oficial',
    title: 'Par oficial del reto',
    description: '',
    id: 'bb8f831177ee0078',
    path: 'par-oficial/analysis.json',
    official: true,
    options: {
      scale_m: 20,
      swir_composite: 'B12-B8A-B04',
      main_fire_only: false,
      external_sources: ['reference_library', 'ems', 'basemap', 'settlements', 'previous_scene'],
      date: '2026-07-24',
    },
  }

  it('el formulario las trae puestas menos la fecha, que es de cada imagen; sin par oficial, las de por defecto', () => {
    expect(declaredFrom(official)).toEqual({
      scaleText: '20',
      swirComposite: 'B12-B8A-B04',
      mainFireOnly: false,
      externalSources: ['reference_library', 'ems', 'basemap', 'settlements', 'previous_scene'],
      date: '',
    })
    expect(declaredFrom(undefined)).toEqual(FORM_DEFAULTS)
    expect(declaredFrom({ ...official, options: undefined })).toEqual(FORM_DEFAULTS)
  })

  it('con ellas y la fecha de su nombre, la huella es la del par oficial', async () => {
    // El vector de backend/tests/cli/test_precompute.py, con la huella que escribiría el precálculo.
    const declared = { ...declaredFrom(official), date: dateFromNames(['2026-07-24_Sentinel-2_L2A_True_color.png']) }
    expect(await computeAnalysisId(bytes('abc'), bytes('defg'), 20, hashedOptions(declared))).toBe(official.id)
  })
})

describe('la fecha sale del nombre de los archivos', () => {
  it('la que pone Copernicus Browser al principio, en los tres pares oficiales', () => {
    expect(
      dateFromNames([
        '2026-08-08-00_00_2026-08-08-23_59_Sentinel-2_L2A_True_color.jpg',
        '2026-08-08-00_00_2026-08-08-23_59_Sentinel-2_L2A_SWIR.jpg',
      ]),
    ).toBe('2026-08-08')
    expect(dateFromNames(['swir.png', '2026-07-21-00_00_2026-07-21-23_59_Sentinel-2_L2A_SWIR.jpg'])).toBe('2026-07-21')
  })

  it('sin fecha en el nombre, o con una que no existe, ninguna', () => {
    expect(dateFromNames([])).toBe('')
    expect(dateFromNames(['true_color.png', 'swir.png'])).toBe('')
    expect(dateFromNames(['2026-02-30-00_00_Sentinel-2_L2A_SWIR.jpg', 'escena-2026-07-24.png'])).toBe('')
  })
})

// Los vectores de arriba, ahora como resultados precalculados con sus opciones en el índice.
describe('el plan B encuentra el resultado precalculado del mismo par', () => {
  const [tc, swir] = [bytes('abc'), bytes('defg')]
  const precomputed = (slug: string, id: string, options?: GalleryEntry['options']): GalleryEntry => ({
    slug,
    title: slug,
    description: '',
    id,
    path: `${slug}/analysis.json`,
    options,
  })
  const withExternal = precomputed('con-externos', 'd2151db297224a6d', {
    scale_m: 20,
    swir_composite: 'B12-B8A-B04',
    main_fire_only: true,
    external_sources: ['reference_library', 'ems', 'basemap', 'settlements', 'previous_scene'],
    date: '2026-07-24',
  })
  const withoutExternal = precomputed('sin-externos', '40966d31fa168fff', {
    scale_m: null,
    swir_composite: 'B12-B8A-B04',
    main_fire_only: true,
    external_sources: [],
    date: '2026-07-24',
  })

  it('el primero de la galería con la huella del par y las opciones con que se calculó', async () => {
    const other = precomputed('otro', '0123456789abcdef', withExternal.options)
    expect(await findPrecomputed([other, withExternal, withoutExternal], tc, swir)).toBe(withExternal)
    expect(await findPrecomputed([withoutExternal, withExternal], tc, swir)).toBe(withoutExternal)
  })

  it('otro par no lo encuentra, ni un resultado sin opciones', async () => {
    expect(await findPrecomputed([withExternal, withoutExternal], tc, bytes('otra'))).toBeUndefined()
    expect(await findPrecomputed([precomputed('viejo', '7b13608d8ecfd01b')], tc, swir)).toBeUndefined()
  })
})
