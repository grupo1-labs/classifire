// @vitest-environment jsdom
import { describe, expect, it } from 'vitest'

import type { NearbySettlement } from '@/api/types'

import { compass, labelCandidate } from './nearby'

function settlement(
  name: string,
  meters: number,
  bearing: number,
  burned = false,
  population: number | null = 3106,
): NearbySettlement {
  return {
    name,
    lonlat: [-4.33, 40.36],
    distance: { value: meters, unit: 'm', range: [meters - 20, meters + 20], bound: null },
    bearing_deg: bearing,
    front_lonlat: [-4.32, 40.35],
    population,
    population_year: 2024,
    in_burned_area: burned,
  }
}

describe('el rumbo en ocho puntos', () => {
  it('cada uno cubre 45° alrededor de su centro, en castellano', () => {
    expect([0, 22.4, 22.6, 90, 180, 247, 270, 312.2, 337.4, 337.6, 359.9].map(compass)).toEqual([
      'N',
      'N',
      'NE',
      'E',
      'S',
      'SO',
      'O',
      'NO',
      'NO',
      'N',
      'N',
    ])
  })
})

describe('los rótulos del mapa', () => {
  it('llevan rótulo los ocho primeros y los de 2.000 hab o más a 8 km o menos; en el móvil, cuatro y 5 km', () => {
    const town = settlement('Pueblo', 7000, 0, false, 2500)
    expect(labelCandidate(town, 20, false)).toBe(true)
    expect(labelCandidate(town, 20, true)).toBe(false)
    expect(labelCandidate(settlement('Aldea', 7000, 0, false, 30), 7, false)).toBe(true)
    expect(labelCandidate(settlement('Aldea', 7000, 0, false, 30), 8, false)).toBe(false)
    expect(labelCandidate(settlement('Aldea', 7000, 0, false, 30), 3, true)).toBe(true)
  })
})
