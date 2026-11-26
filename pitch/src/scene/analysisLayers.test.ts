import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { DEFAULT_BLEND, type Slide } from '../deck/deck'
import { sceneValue } from '../deck/sceneValue'
import { slides } from '../slides'
import { ANALYSIS_FULL, PARTS, analysisSteps, drawScale, partProgress, viewerPlumeArrows, type Analysis, type SmokeDirection } from './analysisLayers'
import { viewerImage } from './appView'
import { GRID } from './emsComparison'
import { KIND_COLOR } from './mapStyle'
import { VIEWER_BOXES, fromApp } from '../testing/app'

// Un análisis del 24 jul como el que da `wildfire analyze` con el par PNG lineal y 20 m/px: con
// las tres capas y la dirección del humo. Sin contornos: los pasos solo leen las medidas. El área de cada
// nivel es la acumulada (ese nivel y los más seguros), así que la del último es la de la capa.
const measure = (value: number, range: [number, number]) => ({ value, unit: 'ha', range, bound: null })
const burnedArea = measure(14439.04, [13035.72, 15968.4])
const fireArea = measure(155.44, [71.44, 264.88])
const smokeArea = measure(60968.52, [59221.08, 62695.12])
const full: Analysis = {
  layers: [
    {
      kind: 'burned_area',
      status: 'ok',
      contours: null,
      measures: {
        area: burnedArea,
        by_level: [
          { level: 'high', area: measure(6713.92, [3871.92, 9993.4]) },
          { level: 'nominal', area: burnedArea },
        ],
      },
    },
    {
      kind: 'active_fire',
      status: 'ok',
      contours: null,
      measures: {
        area: fireArea,
        by_level: [
          { level: 'high', area: measure(67.2, [22.4, 151.96]) },
          { level: 'nominal', area: measure(96.04, [35.0, 197.0]) },
          { level: 'low', area: fireArea },
        ],
      },
    },
    {
      kind: 'smoke',
      status: 'ok',
      contours: null,
      measures: { area: smokeArea, by_level: [{ level: 'nominal', area: smokeArea }] },
    },
  ],
  smoke_direction: {
    toward_deg: 58.7,
    uncertainty_deg: 30,
    reference: 'image',
    plumes: [{ toward_deg: 56.3, source_px: [1725.75, 1225.45] }],
  },
}

describe('analysisSteps', () => {
  it('pone las capas en el orden en que entran: dónde arde, qué se ha quemado, qué tapa el humo y hacia dónde va', () => {
    expect(analysisSteps(full).map((s) => s.id)).toEqual(['active_fire', 'burned_area', 'smoke', 'smoke_direction'])
  })

  it('saca las cifras de las medidas, con su horquilla y la de cada nivel, como el panel de la app', () => {
    // Cada nivel cuenta también los más seguros, para que nadie los sume: el último es la cifra.
    const [fire, burned, smoke, direction] = analysisSteps(full)
    expect(fire).toMatchObject({ title: 'Fuego activo', figure: '155 ha (71–265)', detail: 'alto 67,2 ha (22,4–152) · alto o medio 96 ha (35–197) · alto, medio o bajo 155 ha (71–265)' })
    expect(burned).toMatchObject({ title: 'Área quemada', figure: '14.439 ha (13.036–15.968)', detail: 'probable 6.714 ha (3.872–9.993) · probable o posible 14.439 ha (13.036–15.968)' })
    expect(smoke).toMatchObject({
      title: 'Zona potencialmente oculta',
      figure: '60.969 ha (59.221–62.695)',
      detail: 'El suelo que el humo tapa en True Color',
    })
    expect(direction).toMatchObject({
      title: 'Dirección del humo',
      figure: 'Hacia el NE (±30°)',
      detail: 'Viento en altura del SO, respecto a la imagen',
    })
  })

  it('entra solo lo que trae el análisis: sin humo ni fuego, solo el área quemada', () => {
    const burnedOnly: Analysis = { layers: [full.layers[0]!] }
    expect(analysisSteps(burnedOnly).map((s) => s.id)).toEqual(['burned_area'])
  })

  it('una capa que no aplica no entra, y sin dirección del humo no hay flecha', () => {
    const notApplicable = { kind: 'smoke', status: 'not_applicable', contours: null, measures: null }
    const steps = analysisSteps({ layers: [full.layers[0]!, notApplicable], smoke_direction: null })
    expect(steps.map((s) => s.id)).toEqual(['burned_area'])
  })
})

describe('partProgress: cuándo entra cada parte', () => {
  const s = slides.find((slide) => slide.id === 'transicion') as Slide
  const blend = s.blend ?? DEFAULT_BLEND
  // en la transición, el valor `analysis` sube desde 0 (la clave no lo usa) durante su fundido, el de la cámara
  const opacity = (part: (typeof PARTS)[number], seconds: number) =>
    partProgress(sceneValue(s, 'analysis', 0, { from: 0, elapsed: seconds }), part)
  const times = Array.from({ length: 401 }, (_, i) => (blend * i) / 400)
  const start = (part: (typeof PARTS)[number]) => times.find((t) => opacity(part, t) > 0)!
  const end = (part: (typeof PARTS)[number]) => times.find((t) => opacity(part, t) === 1)!

  it('la transición lleva el valor hasta el final del análisis: ANALYSIS_FULL', () => {
    expect(sceneValue(s, 'analysis', 0)).toBe(ANALYSIS_FULL)
  })

  it('primero se traza el perímetro del incendio; después, en ~1 s, el área quemada y el fuego activo', () => {
    expect(opacity('fire_perimeter', 0)).toBe(0)
    expect(start('burned_area')).toBeGreaterThan(end('fire_perimeter') - 0.3)
    expect(start('active_fire')).toBeGreaterThanOrEqual(start('burned_area'))
    expect(end('active_fire') - start('burned_area')).toBeGreaterThan(0.6)
    expect(end('active_fire') - start('burned_area')).toBeLessThan(1.3)
  })

  it('y todo ha entrado antes de que llegue la cámara y se funda la app, flecha incluida', () => {
    for (const part of PARTS) {
      expect(end(part), part).toBeLessThan(blend - 0.2)
      expect(opacity(part, blend - 0.2), part).toBe(1)
    }
  })

  it('con el valor entero (sin fundido, en las capturas), está todo', () => {
    for (const part of PARTS) expect(partProgress(ANALYSIS_FULL, part)).toBe(1)
  })
})

describe('los colores', () => {
  it('son los del visor de la app (frontend/src/viewer/styles.ts)', () => {
    const styles = readFileSync(new URL('../../../frontend/src/viewer/styles.ts', import.meta.url), 'utf8')
    for (const [kind, rgb] of Object.entries(KIND_COLOR)) {
      expect(styles).toContain(`${kind}: [${rgb.join(', ')}]`)
    }
  })
})

describe('viewerPlumeArrows', () => {
  it('son las flechas del visor de la app donde pinta la imagen: 64 px de pantalla a su zoom (plumeArrows de smokeDirection.ts)', async () => {
    const { fitView } = await fromApp<{
      fitView: (grid: { width: number; height: number }, w: number, h: number) => { zoom: number }
    }>('viewer/view.ts')
    const { plumeArrows } = await fromApp<{
      plumeArrows: (direction: SmokeDirection, zoom: number) => { shaft: number[][]; head: number[][] }[]
    }>('viewer/smokeDirection.ts')
    const direction: SmokeDirection = {
      toward_deg: 58.7,
      uncertainty_deg: 30,
      reference: 'image',
      plumes: [
        { toward_deg: 56.3, source_px: [1725.75, 1225.45] },
        { toward_deg: 61.2, source_px: [2410.5, 1530.25] },
      ],
    }
    const { viewer } = VIEWER_BOXES[0]!
    const expected = plumeArrows(direction, fitView(GRID, viewer.width, viewer.height).zoom)
    const arrows = viewerPlumeArrows(direction, viewerImage(viewer, GRID))
    expect(arrows).toHaveLength(2)
    arrows.forEach((arrow, i) => {
      ;[...arrow.shaft, ...arrow.head].forEach(([x, y], j) => {
        const [ex, ey] = [...expected[i]!.shaft, ...expected[i]!.head][j]!
        expect(x).toBeCloseTo(ex!, 6)
        expect(y).toBeCloseTo(ey!, 6)
      })
    })
  })
})

describe('drawScale', () => {
  it('pinta los grosores y las tramas en px de pantalla: 3 píxeles de la escena por px a 1920 de ancho, en proporción a otros', () => {
    expect(drawScale(1920)).toBe(3)
    for (const width of [1024, 1280, 1366, 2560]) expect(drawScale(width) / ((3 * 1920) / width)).toBeCloseTo(1, 1)
  })

  it('en la transición, a menos de un 16 % de la escala con que el visor de la app enseña la imagen', () => {
    for (const { viewport, viewer } of VIEWER_BOXES) {
      const visor = GRID.width / viewerImage(viewer, GRID).width
      expect(Math.abs(drawScale(viewport.width) / visor - 1)).toBeLessThan(0.16)
    }
  })
})
