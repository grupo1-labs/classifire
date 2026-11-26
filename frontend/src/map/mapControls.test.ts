// @vitest-environment jsdom
import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { describe, expect, it, vi } from 'vitest'

import type { Analysis, Contours, Layer, Level } from '@/api/types'
import { makeAnalysis, makeLayer } from '@/viewer/fixtures'

import { availableLayers, type LayerToggles, MAP_INITIAL, useLayerToggles } from './mapControls'

/** Una capa del fixture con sus contornos también en lon/lat (los mismos números). */
function lonLatLayer(kind: Layer['kind'], levels: Level[]): Layer {
  const layer = makeLayer(kind, levels)
  const contours: Contours = { ...layer.contours!, lonlat: layer.contours!.pixel }
  return { ...layer, contours }
}

/** El área quemada con la línea del perímetro del incendio en lon/lat. */
function withPerimeter(layer: Layer): Layer {
  return {
    ...layer,
    fire_perimeter: {
      pixel: { type: 'MultiPolygon', coordinates: [] },
      lonlat: { type: 'MultiPolygon', coordinates: [] },
    } as unknown as Layer['fire_perimeter'],
  }
}

/** Lo que enciende «Capas» al abrir el mapa. */
function initial(): LayerToggles {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  let shown: LayerToggles | null = null
  function Probe() {
    shown = useLayerToggles(MAP_INITIAL).shown
    return null
  }
  const root = createRoot(document.createElement('div'))
  act(() => root.render(createElement(Probe)))
  act(() => root.unmount())
  vi.unstubAllGlobals()
  return shown!
}

describe('las capas por defecto (la variante B de la maqueta del cliente final)', () => {
  it('encendidas, toda la Situación menos las zonas que se salvaron, y el agua, el viento a 10 m y la cuadrícula; apagados, los anillos, la ciudad y el viento a ~1.500 m', () => {
    const shown = initial()
    const on = Object.entries(shown)
      .filter(([, value]) => value)
      .map(([key]) => key)
    expect(on.sort()).toEqual([
      'burned',
      'fire',
      'firePerimeter',
      'grid',
      'nearby',
      'roads',
      'smoke',
      'water',
      'windGround',
    ])
    expect(shown.windAloft).toBe(false)
  })

  it('sin la capa de Copernicus EMS: sale de la web', () => {
    expect('ems' in initial()).toBe(false)
  })
})

describe('lo que aplica a un análisis en el mapa', () => {
  const analysis: Analysis = {
    ...makeAnalysis([
      withPerimeter(lonLatLayer('burned_area', ['high', 'nominal'])),
      lonLatLayer('active_fire', ['high']),
      lonLatLayer('smoke', ['nominal']),
    ]),
    georeference: {
      source: 'registration',
      crs: 'EPSG:32630',
      transform: [20, 0, 380000, 0, -20, 4480000],
      corners_lonlat: [
        [-4.4, 40.5],
        [-4.3, 40.5],
        [-4.3, 40.4],
        [-4.4, 40.4],
      ],
      residual_m: 8,
      inliers: 120,
      reference_scene: 'Sierra Oeste',
    },
  }

  it('el perímetro aparte del área quemada, los anillos con el fuego activo y la cuadrícula, situado en el mapa', () => {
    expect([...availableLayers(analysis, false)]).toEqual([
      'firePerimeter',
      'burned',
      'saved',
      'fire',
      'smoke',
      'rings',
      'grid',
      'levels',
    ])
  })

  it('las carreteras afectadas y los dos vientos, con las capas precalculadas del par', () => {
    const shown = [...availableLayers(analysis, false, 'lonlat', { roads: true, wind: true })]
    expect(shown).toEqual(expect.arrayContaining(['roads', 'windGround', 'windAloft']))
    expect(shown.indexOf('roads')).toBeLessThan(shown.indexOf('rings'))
    expect([...availableLayers(analysis, false, 'lonlat', { roads: false, wind: true })]).not.toContain('roads')
    expect([...availableLayers(analysis, false)]).not.toContain('windGround')
    expect([...availableLayers(analysis, false, 'pixel', { roads: true, wind: true })]).not.toContain('roads')
  })

  it('en los píxeles del visor, el perímetro aparte del área quemada, como en el mapa, y sin anillos ni cuadrícula', () => {
    expect([...availableLayers(analysis, false, 'pixel')]).toEqual([
      'firePerimeter',
      'burned',
      'saved',
      'fire',
      'smoke',
      'levels',
    ])
  })

  it('sin la línea del perímetro del incendio (un análisis guardado antes de ella), ni el perímetro aparte ni las zonas que se salvaron', () => {
    const old: Analysis = {
      ...analysis,
      layers: analysis.layers.map((l) => (l.kind === 'burned_area' ? { ...l, fire_perimeter: null } : l)),
    }
    expect([...availableLayers(old, false, 'pixel')]).toEqual(['burned', 'fire', 'smoke', 'levels'])
  })
})
