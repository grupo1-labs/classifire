import { describe, expect, it } from 'vitest'

import type { SmokeDirection } from '@/api/types'

import { ARROW_PX, plumeArrows, smokeDirectionLayers, smokeDirectionText, type Point } from './smokeDirection'

/** Rumbo de `a` a `b` (y hacia abajo, en la imagen y en la pantalla): 0° arriba, en sentido horario. */
function bearing([ax, ay]: Point, [bx, by]: Point): number {
  return ((Math.atan2(bx - ax, ay - by) * 180) / Math.PI + 360) % 360
}

const distance = ([ax, ay]: Point, [bx, by]: Point) => Math.hypot(bx - ax, by - ay)

/** Una dirección de una sola pluma, que sale de (100, 100). */
function onePlume(toward_deg: number, uncertainty_deg = 30): SmokeDirection {
  return {
    toward_deg,
    uncertainty_deg,
    reference: 'image',
    plumes: [{ toward_deg, uncertainty_deg, source_px: [100, 100], smoke_px: [100, 40] }],
  }
}

/** `wildfire analyze` con `cb-por-defecto` del 24 jul, sin escala: dos plumas, la oeste (la que más pesa) y la este. */
const JUL24: SmokeDirection = {
  toward_deg: 58.671360258703984,
  uncertainty_deg: 30,
  reference: 'image',
  plumes: [
    {
      toward_deg: 56.30902007286454,
      uncertainty_deg: 30,
      source_px: [1737.319944598338, 1218.6939058171747],
      smoke_px: [2783.706193089958, 521.0790043439785],
    },
    {
      toward_deg: 62.549607583391946,
      uncertainty_deg: 30,
      source_px: [2712.4491417673235, 1511.2705022250477],
      smoke_px: [3369.5581020316854, 1169.9240143192476],
    },
  ],
}

/** Lo mismo con el 26 jul: el consenso es ancho y el punto medio de los dos frentes cae dentro del humo. */
const JUL26: SmokeDirection = {
  toward_deg: 156.71649875712572,
  uncertainty_deg: 76.36334864870122,
  reference: 'image',
  plumes: [
    {
      toward_deg: 157.49310641700768,
      uncertainty_deg: 76.36334864870122,
      source_px: [1253.8660714285716, 1558.875],
      smoke_px: [1447.9702448085036, 2027.324504585129],
    },
    {
      toward_deg: 153.72012730142256,
      uncertainty_deg: 72.7824354790568,
      source_px: [2527.52752293578, 1203.7128440366973],
      smoke_px: [2857.7225794989067, 1872.403054810422],
    },
  ],
}

/** El zoom de la vista ajustada con la escena de 3864 × 2564 en un portátil. */
const FIT_ZOOM = -2.03

describe('la dirección del humo en palabras', () => {
  it('el 24 jul: hacia el NE de la imagen, con el viento en altura del SO', () => {
    expect(smokeDirectionText(JUL24)).toBe('Humo hacia el NE (±30°, respecto a la imagen): viento en altura del SO')
  })

  it('el 26 jul: hacia el SE, con una incertidumbre ancha', () => {
    expect(smokeDirectionText(JUL26)).toBe('Humo hacia el SE (±76°, respecto a la imagen): viento en altura del NO')
  })

  it('sin dirección no hay rumbo: el porqué lo dice el aviso de la capa de humo', () => {
    expect(smokeDirectionText(null)).toBe('Sin dirección del humo')
  })

  it('dice los 8 rumbos y el viento en altura, que viene del contrario', () => {
    const expected: [number, string, string][] = [
      [0, 'N', 'S'],
      [45, 'NE', 'SO'],
      [90, 'E', 'O'],
      [135, 'SE', 'NO'],
      [180, 'S', 'N'],
      [225, 'SO', 'NE'],
      [270, 'O', 'E'],
      [315, 'NO', 'SE'],
    ]
    for (const [deg, toward, from] of expected) {
      expect(smokeDirectionText(onePlume(deg)), `${deg}°`).toBe(
        `Humo hacia el ${toward} (±30°, respecto a la imagen): viento en altura del ${from}`,
      )
    }
  })

  it('cada rumbo cubre ±22,5° alrededor del suyo', () => {
    const towardWord = (deg: number) => smokeDirectionText(onePlume(deg)).split(' ')[3]
    expect([22.4, 22.6, 337.4, 337.6, 359.9].map(towardWord)).toEqual(['N', 'NE', 'NO', 'N', 'N'])
  })

  it('dice a qué está referida y redondea la incertidumbre a grados', () => {
    const north: SmokeDirection = { ...onePlume(60, 67.5), reference: 'true_north' }
    expect(smokeDirectionText(north)).toBe('Humo hacia el NE (±68°, respecto al norte): viento en altura del SO')
  })
})

describe('sobre la imagen, una flecha por pluma', () => {
  it('sale del centro de su frente y apunta a su rumbo: 0° es arriba, en sentido horario', () => {
    const [up] = plumeArrows(onePlume(0), 0)
    expect(up!.shaft[0]).toEqual([100, 100])
    expect(up!.shaft[1][0]).toBeCloseTo(100)
    expect(up!.shaft[1][1]).toBeLessThan(100)

    const [right] = plumeArrows(onePlume(90), 0)
    expect(right!.shaft[0]).toEqual([100, 100])
    expect(right!.shaft[1][0]).toBeGreaterThan(100)
    expect(right!.shaft[1][1]).toBeCloseTo(100)
  })

  it('con varias plumas, cada una sale de su frente: el 24 jul, las dos hacia el NE', () => {
    const arrows = plumeArrows(JUL24, FIT_ZOOM)
    expect(arrows).toHaveLength(2)
    arrows.forEach(({ shaft: [from, tip] }, i) => {
      const plume = JUL24.plumes[i]!
      expect(from).toEqual(plume.source_px)
      expect(bearing(from, tip)).toBeCloseTo(plume.toward_deg, 6)
      expect(bearing(from, tip)).toBeGreaterThan(22.5)
      expect(bearing(from, tip)).toBeLessThan(67.5)
    })
  })

  it('mide lo mismo en pantalla a cualquier zoom y acaba en punta', () => {
    for (const zoom of [-2, 0, 3]) {
      const { shaft, head } = plumeArrows(onePlume(90), zoom)[0]!
      const [from, tip] = shaft
      expect(distance(from, tip) * 2 ** zoom, `zoom ${zoom}`).toBeCloseTo(ARROW_PX, 6)
      expect(head[1]).toEqual(tip)
      for (const end of [head[0], head[2]]) expect(distance(from, end)).toBeLessThan(distance(from, tip))
    }
  })

  it('sin plumas no hay flechas', () => {
    expect(plumeArrows({ ...JUL24, plumes: [] }, 0)).toEqual([])
  })
})

describe('sobre la imagen, solo las flechas', () => {
  it('no se pinta encima de la pluma: sobre la imagen solo van las flechas, trazos abiertos desde los frentes', () => {
    // Antes, el sector salía del frente (o del punto medio de los frentes): con una pluma tapaba su arranque, y el
    // 26 jul su vértice caía dentro del humo.
    for (const direction of [JUL26, onePlume(157)]) {
      const [casing] = smokeDirectionLayers(direction, FIT_ZOOM)
      const drawn = casing!.props.data as Point[][]
      expect(drawn).toEqual(plumeArrows(direction, FIT_ZOOM).flatMap(({ shaft, head }) => [shaft, head]))
      for (const path of drawn) expect(path.at(-1)).not.toEqual(path[0])
      for (const point of drawn.flat()) {
        const nearest = Math.min(...direction.plumes.map((p) => distance(p.source_px, point)))
        expect(nearest * 2 ** FIT_ZOOM).toBeLessThanOrEqual(ARROW_PX + 1e-6)
      }
    }
  })

  it('sin dirección no dibuja ninguna flecha', () => {
    expect(smokeDirectionLayers(null, -2)).toHaveLength(0)
  })
})
