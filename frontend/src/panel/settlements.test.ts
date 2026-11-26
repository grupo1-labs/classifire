import { describe, expect, it } from 'vitest'

import type { NearbySettlement } from '@/api/types'
import type { Propagation } from '@/capas'

import { arrivals, bearingText, distanceText, settlementOrder, threatenedBy } from './settlements'

function settlement(name: string, meters: number, inside = false): NearbySettlement {
  return {
    name,
    lonlat: [0, 0],
    distance: { value: meters, unit: 'm', range: [meters - 10, meters + 10], bound: null },
    bearing_deg: 0,
    front_lonlat: [0, 0],
    population: null,
    population_year: null,
    in_burned_area: inside,
  }
}

describe('el orden de la lista de núcleos', () => {
  it('primero los que están dentro del área quemada; después, del más cercano al más lejano', () => {
    // Como en el análisis: por distancia al frente activo, y La Rinconada, dentro de lo quemado, a 1,6 km de él.
    const settlements = [
      settlement('Piedralaves', 878),
      settlement('Costa de Madrid', 908),
      settlement('La Rinconada', 1600, true),
      settlement('Nogalillo', 1500),
    ]
    const order = settlementOrder(settlements).map((i) => settlements[i]!.name)
    expect(order).toEqual(['La Rinconada', 'Piedralaves', 'Costa de Madrid', 'Nogalillo'])
  })

  it('en lo modelado, entre los dos grupos, los alcanzados hasta el paso, por hora de llegada', () => {
    const settlements = [
      settlement('Piedralaves', 878),
      settlement('Costa de Madrid', 908),
      settlement('La Rinconada', 1600, true),
      settlement('Nogalillo', 1500),
      settlement('Casillas', 1700),
    ]
    // Las llegadas de la propagación desde el par, en minutos: La Rinconada ya ardía; Casillas, no llega.
    const arrivals = [951, 473, 0, 1174, null]
    const names = (hours: number) =>
      settlementOrder(settlements, threatenedBy(settlements, arrivals, hours)).map((i) => settlements[i]!.name)
    // A +24 h, Costa de Madrid (~7 h 53 min) antes que Piedralaves (~15 h 51 min) y que Nogalillo (~19 h 34 min).
    expect(names(24)).toEqual(['La Rinconada', 'Costa de Madrid', 'Piedralaves', 'Nogalillo', 'Casillas'])
    // A +12 h solo ha llegado a Costa de Madrid: los demás, por distancia (no se recalcula: es un dato de la imagen).
    expect(names(12)).toEqual(['La Rinconada', 'Costa de Madrid', 'Piedralaves', 'Nogalillo', 'Casillas'])
    expect(names(6)).toEqual(['La Rinconada', 'Piedralaves', 'Costa de Madrid', 'Nogalillo', 'Casillas'])
    expect(threatenedBy(settlements, arrivals, 12)).toEqual([null, 473, null, null, null])
  })

  it('uno dentro del área quemada no es un alcanzado, aunque el modelo le dé una llegada', () => {
    const settlements = [settlement('La Rinconada', 1600, true), settlement('Piedralaves', 878)]
    expect(threatenedBy(settlements, [120, 951], 24)).toEqual([null, 951])
  })
})

describe('la llegada a cada núcleo, de la propagación precalculada', () => {
  it('va en el orden del análisis, el mismo de la propagación de ese análisis', () => {
    const settlements = [settlement('Piedralaves', 878), settlement('Costa de Madrid', 908), settlement('Lejos', 9000)]
    const propagation = {
      settlements: [
        { name: 'Piedralaves', lonlat: [0, 0], arrival_min: 951 },
        { name: 'Costa de Madrid', lonlat: [0, 0], arrival_min: 473 },
        { name: 'Lejos', lonlat: [0, 0], arrival_min: null },
      ],
    } as Propagation
    expect(arrivals(settlements, propagation)).toEqual([951, 473, null])
    expect(arrivals(settlements, null)).toEqual([null, null, null])
  })
})

describe('las distancias y los rumbos de la lista y de la ficha', () => {
  it('en metros, de 10 en 10, por debajo de 1 km; en km, con un decimal por debajo de 10 km', () => {
    expect(distanceText(878)).toBe('880 m')
    expect(distanceText(0)).toBe('0 m')
    expect(distanceText(1237)).toBe('1,2 km')
    // 996 m, de 10 en 10, ya son 1.000: entonces, en km.
    expect(distanceText(996)).toBe('1,0 km')
    expect(distanceText(12_345)).toBe('12 km')
  })

  it('el rumbo, con el nombre del punto cardinal y los grados', () => {
    expect(bearingText(282.33)).toBe('al oeste del frente activo · 282°')
    expect(bearingText(42)).toBe('al noreste del frente activo · 42°')
  })
})
