import { describe, expect, it } from 'vitest'

import { colorDifference, over, VISIONS } from './colorVision'
import { CONTEXT_KINDS } from './context'
import {
  DATA_COLOR,
  DATA_FILL,
  type DataFill,
  type DataLayer,
  FILL_ALPHA,
  KIND_COLOR,
  levelStyle,
  type Rgb,
  SAVED_ZONES_FILL,
} from './styles'

describe('estilo por nivel', () => {
  it('alto relleno, medio rayado y bajo solo contorno punteado', () => {
    expect(levelStyle('high')).toEqual({ fill: 'solid', dashed: false })
    expect(levelStyle('nominal')).toEqual({ fill: 'hatch', dashed: false })
    expect(levelStyle('low')).toEqual({ fill: 'none', dashed: true })
  })

  it('el color es de la capa y la opacidad no cambia con el nivel', () => {
    expect(KIND_COLOR.burned_area).not.toEqual(KIND_COLOR.active_fire)
    expect(typeof FILL_ALPHA).toBe('number')
  })
})

/** Los fondos sobre los que pintamos: los 8 colores dominantes de cada imagen, del que más ocupa al que menos
 *  (`uv run scripts/colores_de_fondo.py`). */
const BACKGROUNDS: Record<string, Rgb[]> = {
  'Ávila-Madrid, True Color': [
    [160, 136, 102], [178, 156, 129], [124, 114, 89], [198, 179, 156],
    [155, 148, 137], [177, 180, 180], [120, 104, 53], [74, 76, 38],
  ],
  'Ávila-Madrid, SWIR': [
    [125, 158, 78], [164, 162, 105], [205, 222, 164], [83, 161, 50],
    [155, 213, 117], [89, 213, 56], [99, 156, 125], [110, 72, 52],
  ],
  'Niebla, True Color': [
    [169, 149, 127], [149, 132, 112], [192, 172, 147], [135, 127, 111],
    [145, 139, 129], [154, 156, 153], [123, 118, 97], [171, 174, 174],
  ],
  'Niebla, SWIR': [
    [101, 156, 70], [128, 148, 80], [168, 202, 114], [193, 185, 122],
    [91, 133, 95], [103, 187, 72], [138, 104, 75], [220, 234, 184],
  ],
  'La Mierla, True Color': [
    [144, 132, 100], [184, 163, 132], [115, 113, 70], [85, 94, 45],
    [119, 112, 88], [145, 135, 119], [177, 175, 171], [81, 83, 55],
  ],
  'La Mierla, SWIR': [
    [95, 163, 56], [124, 154, 72], [83, 185, 49], [181, 216, 148],
    [123, 132, 83], [76, 222, 39], [139, 87, 64], [79, 67, 47],
  ],
  'Ortofoto PNOA, z13': [
    [89, 88, 75], [69, 71, 59], [108, 105, 92], [132, 126, 109],
    [155, 147, 127], [44, 51, 40], [116, 110, 87], [182, 174, 154],
  ],
}

/** El umbral, fijado antes de medir: 10 veces la diferencia que se nota con dos parches
 *  grandes juntos (ΔE2000 ≈ 1). Lo que pintamos son trazos de 1 a 3 px y tramas sobre una imagen con textura, y con
 *  marcas pequeñas hace falta varias veces más diferencia para notarla (Stone, Szafir y Setlur, 2014). */
const MIN_DELTA_E = 10

/** Cómo se ve una capa sobre un fondo: su relleno, con su opacidad, sobre el fondo y, si va encima de otra capa, también
 *  sobre el relleno de esa; y su línea, opaca. */
function paints(layer: DataLayer, background: Rgb): { what: string; color: Rgb }[] {
  const color = DATA_COLOR[layer]
  const { alpha, above }: DataFill = DATA_FILL[layer]
  if (alpha === null) return [{ what: 'línea', color }]
  const fills = [{ what: 'relleno', color: over(color, alpha, background) }]
  if (above) {
    const below = over(DATA_COLOR[above], DATA_FILL[above].alpha ?? 0, background)
    fills.push({ what: `relleno sobre ${above}`, color: over(color, alpha, below) })
  }
  return [...fills, { what: 'línea', color }]
}

describe('los colores de los datos con daltonismo', () => {
  it(`cada par de capas se distingue (ΔE2000 ≥ ${MIN_DELTA_E}) con visión normal y con las tres simulaciones, sobre cada fondo`, () => {
    const layers = Object.keys(DATA_COLOR) as DataLayer[]
    // De cada par de pinturas y visión que no llega, la peor diferencia y su fondo.
    const worst = new Map<string, { difference: number; background: string }>()
    for (const [i, a] of layers.entries()) {
      for (const b of layers.slice(i + 1)) {
        for (const [image, colors] of Object.entries(BACKGROUNDS)) {
          for (const background of colors) {
            for (const pa of paints(a, background)) {
              for (const pb of paints(b, background)) {
                for (const vision of VISIONS) {
                  const difference = colorDifference(pa.color, pb.color, vision)
                  const key = `${a} (${pa.what}) / ${b} (${pb.what}), ${vision}`
                  if (difference < Math.min(MIN_DELTA_E, worst.get(key)?.difference ?? Infinity))
                    worst.set(key, { difference, background: `${image} [${background.join(', ')}]` })
                }
              }
            }
          }
        }
      }
    }
    const failures = [...worst].map(([key, { difference, background }]) => `${key}: ΔE ${difference.toFixed(1)} sobre ${background}`)
    expect(failures).toEqual([])
  })

  it(`el agua y la ciudad se distinguen de las zonas que se salvaron como las pinta el Visor, su trama sin línea (ΔE2000 ≥ ${MIN_DELTA_E})`, () => {
    const failures: string[] = []
    for (const kind of CONTEXT_KINDS) {
      for (const [image, colors] of Object.entries(BACKGROUNDS)) {
        for (const background of colors) {
          const saved = over(SAVED_ZONES_FILL.color, SAVED_ZONES_FILL.hatchAlpha, background)
          for (const paint of paints(kind, background)) {
            for (const vision of VISIONS) {
              const difference = colorDifference(paint.color, saved, vision)
              const where = `${image} [${background.join(', ')}]`
              if (difference < MIN_DELTA_E)
                failures.push(`${kind} (${paint.what}), ${vision}: ΔE ${difference.toFixed(1)} sobre ${where}`)
            }
          }
        }
      }
    }
    expect(failures).toEqual([])
  })
})
