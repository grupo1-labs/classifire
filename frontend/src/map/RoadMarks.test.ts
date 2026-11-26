import { describe, expect, it } from 'vitest'

import type { AffectedRoad } from '@/capas'

import { ROAD_PAINT, roadFeatures, roadPoints } from './RoadMarks'

const lines = (...coordinates: [number, number][][]) => ({ type: 'MultiLineString' as const, coordinates })
const NONE = lines()

const road = (ref: string | null, parts: Partial<Pick<AffectedRoad, 'course' | 'cut' | 'at_risk'>>): AffectedRoad => {
  const cut = parts.cut ?? NONE
  const atRisk = parts.at_risk ?? NONE
  return {
    ref,
    name: null,
    road_class: 'primary',
    states: cut.coordinates.length ? ['in_burned_area'] : ['near_active_fire'],
    crossings: 0,
    crossings_lonlat: [],
    burned_length_m: 0,
    active_fire_distance_m: 300,
    label_lonlat: [-4.3, 40.4],
    geometry: lines(...cut.coordinates, ...atRisk.coordinates),
    course: parts.course ?? NONE,
    cut,
    at_risk: atRisk,
  }
}

/** Una línea de dos puntos en el meridiano `lon`. */
const meridian = (lon: number) =>
  lines([
    [lon, 40.4],
    [lon, 40.41],
  ])

describe('las carreteras afectadas en el mapa', () => {
  it('lo cortado va a trozos, como una vía interrumpida; lo que está en riesgo, continuo', () => {
    expect(ROAD_PAINT.cut['line-dasharray']).toBeDefined()
    expect(ROAD_PAINT.risk).not.toHaveProperty('line-dasharray')
  })

  it('de cada carretera, su recorrido, lo cortado y lo que está en riesgo, con su puesto en la lista; sin lo vacío', () => {
    const [course, cut, atRisk] = [meridian(-4.5), meridian(-4.3), meridian(-4.2)]
    const features = roadFeatures([road('M-501', { course, cut }), road(null, { course, at_risk: atRisk })]).features
    expect(features.map((f) => [f.properties?.kind, f.properties?.i, f.geometry])).toEqual([
      ['course', 0, course],
      ['course', 1, course],
      ['cut', 0, cut],
      ['risk', 1, atRisk],
    ])
  })

  it('para encuadrarla, todos los puntos de lo afectado, sin su recorrido', () => {
    expect(roadPoints(road('M-501', { course: meridian(-4.5), cut: meridian(-4.3), at_risk: meridian(-4.2) }))).toHaveLength(4)
  })
})
