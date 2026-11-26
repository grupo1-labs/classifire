import { describe, expect, it } from 'vitest'

import type { Analysis, Layer, NearbySettlement } from '@/api/types'
import type { GalleryEntry } from '@/gallery/entries'
import { makeAnalysis, makeLayer } from '@/viewer/fixtures'

import { incidentName } from './incident'

const entry = (title: string): GalleryEntry => ({ slug: 's', title, description: '', id: 'x', path: 's/analysis.json' })
const fire: Layer[] = [makeLayer('burned_area', ['high']), makeLayer('active_fire', ['nominal'])]

describe('el nombre del incendio en la barra de arriba', () => {
  it('el del par, de la galería: «Incendio de Niebla», con la provincia debajo', () => {
    expect(incidentName(makeAnalysis(fire), entry('Niebla (Huelva), 8 ago 2026'))).toEqual({
      title: 'Incendio de Niebla',
      subtitle: 'Huelva',
      province: 'Huelva',
    })
  })

  it('un par con dos sitios en el nombre va sin «de»: «Incendio Ávila-Madrid»', () => {
    expect(incidentName(makeAnalysis(fire), entry('Ávila-Madrid, 26 jul 2026')).title).toBe('Incendio Ávila-Madrid')
  })

  it('sin galería, un par subido; sin nada por encima del nivel bajo, no habla de un incendio', () => {
    expect(incidentName(makeAnalysis(fire), undefined)).toEqual({
      title: 'Incendio',
      subtitle: 'par subido',
      province: null,
    })
    const low = [makeLayer('burned_area', ['low'])]
    expect(incidentName(makeAnalysis(low), entry('La Mierla (Guadalajara), 21 jul 2026')).title).toBe(
      'Sin incendio detectado en La Mierla',
    )
  })

  it('«junto a» el núcleo que nombra la zona principal, solo si tiene 1.000 habitantes o más', () => {
    const near = (name: string, population: number): NearbySettlement => ({
      name,
      lonlat: [-4.69, 40.31],
      distance: { value: 800, unit: 'm', range: [790, 810], bound: null },
      bearing_deg: 0,
      front_lonlat: [-4.69, 40.31],
      population,
      population_year: 2024,
      in_burned_area: false,
    })
    const located = (settlement: NearbySettlement): Analysis => ({
      ...makeAnalysis(fire),
      georeference: {
        source: 'registration',
        crs: 'EPSG:4326',
        transform: [1, 0, 0, 0, -1, 0],
        corners_lonlat: [
          [-4.7, 40.32],
          [-4.68, 40.32],
          [-4.68, 40.3],
          [-4.7, 40.3],
        ],
        residual_m: 10,
        inliers: 100,
        reference_scene: null,
      },
      nearby: { radius_m: 10_000, attribution: 'IGN', settlements: [settlement] },
    })
    const withComponents = (analysis: Analysis): Analysis => ({
      ...analysis,
      layers: analysis.layers.map((l) => ({
        ...l,
        measures: {
          area: { value: 100, unit: 'ha', range: [90, 110], bound: null },
          perimeter: { value: 100, unit: 'm', range: null, bound: 'lower' },
          by_level: [],
          component_count: 1,
          components: [
            {
              area: { value: 100, unit: 'ha', range: [90, 110], bound: null },
              centroid_px: [5, 4],
              centroid_lonlat: [-4.69, 40.31],
              bbox_px: [0, 0, 10, 8],
            },
          ],
        },
      })),
    })
    const town = withComponents(located(near('Piedralaves', 2118)))
    expect(incidentName(town, entry('Ávila-Madrid, 26 jul 2026')).subtitle).toBe('junto a Piedralaves')
    const hamlet = withComponents(located(near('Fuente de la Salud', 30)))
    expect(incidentName(hamlet, entry('Ávila-Madrid, 26 jul 2026')).subtitle).toBeNull()
  })
})
