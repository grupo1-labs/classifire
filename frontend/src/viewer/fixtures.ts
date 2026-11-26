import type { Analysis, ContextKind, ContextLayer, Layer } from '@/api/types'

/** Un análisis mínimo y válido del contrato, para las pruebas de la web. */
export function makeAnalysis(layers: Layer[] = [], extras: Analysis['extras'] = []): Analysis {
  const known = { status: 'known' as const, value: 'x', note: null }
  return {
    schema_version: '1.0.0',
    id: '0123456789abcdef',
    source: { true_color_name: 'tc.png', swir_name: 'sw.png', input_variant: 'png-lineal' },
    grid: { width: 10, height: 8 },
    scale_m: null,
    images: {
      true_color: { path: 'true_color.png', width: 10, height: 8 },
      swir: { path: 'swir.png', width: 10, height: 8 },
    },
    input_quality: { size: known, format: known, render: known, scale: known, georeference: known },
    layers,
    timings: { read: 0.5, scene: 1, detectors: 0.25, measures: 2, write: 0.1, total: 3.9 },
    extras,
    warnings: [],
  }
}

export function makeLayer(kind: Layer['kind'], levels: Array<'high' | 'nominal' | 'low'>, ok = true): Layer {
  const square: [number, number][][] = [
    [
      [0, 0],
      [1, 0],
      [1, 1],
      [0, 0],
    ],
  ]
  return {
    id: `${kind}-test`,
    kind,
    detector: 'test',
    method: 'prueba',
    status: ok ? 'ok' : 'not_applicable',
    reason: ok ? null : 'Falta la banda B12 en la escena.',
    contours: ok
      ? {
          pixel: {
            type: 'FeatureCollection',
            features: levels.map((level) => ({
              type: 'Feature',
              geometry: { type: 'MultiPolygon', coordinates: [square] },
              properties: { level, reasons: level === 'low' ? ['clipped'] : [] },
            })),
          },
          lonlat: null,
        }
      : null,
    measures: null,
    warnings: [],
  }
}

/** Una capa de contexto como la trae el análisis: un cuadrado en píxeles y, con la imagen situada,
 *  el mismo en lon/lat; o que no aplica, sin ellos. */
export function makeContextLayer(kind: ContextKind, { lonlat = true, ok = true } = {}): ContextLayer {
  const shape = {
    type: 'MultiPolygon' as const,
    coordinates: [
      [
        [
          [0, 0],
          [4, 0],
          [4, 4],
          [0, 0],
        ] as [number, number][],
      ],
    ],
  }
  return {
    kind,
    method: 'prueba',
    status: ok ? 'ok' : 'not_applicable',
    reason: ok ? null : 'Necesita la imagen situada en el mapa.',
    pixel: ok ? shape : null,
    lonlat: ok && lonlat ? shape : null,
    area: null,
    warnings: [],
  }
}
