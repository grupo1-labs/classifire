import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { TERRAIN_CAMERA } from '../scene/mapFrame'
import { OFFICIAL_PAIR_SLUG, transitionEnd } from './appLink'

const read = (path: string) => JSON.parse(readFileSync(new URL(path, import.meta.url), 'utf8')) as unknown

describe('transitionEnd', () => {
  it('acaba en la vista 3D de la app, la de la final; en su visor, solo con ?transicion=2d', () => {
    expect(transitionEnd('')).toBe('3d')
    expect(transitionEnd('?transicion=3d')).toBe('3d')
    expect(transitionEnd('?f=60')).toBe('3d')
    expect(transitionEnd('?transicion=2d')).toBe('2d')
    expect(transitionEnd('?f=60&transicion=2d')).toBe('2d')
    expect(transitionEnd('?transicion=2D')).toBe('3d')
  })
})

describe('el resultado que abre la app de detrás', () => {
  it('es el del par oficial principal, y está en la galería como oficial', () => {
    const [principal] = read('../../../data/reto/par-oficial.json') as { slug: string }[]
    const gallery = read('../../../frontend/public/results/index.json') as { results: { slug: string; official?: boolean }[] }
    expect(OFFICIAL_PAIR_SLUG).toBe(principal!.slug)
    expect(gallery.results.find((r) => r.slug === OFFICIAL_PAIR_SLUG)?.official).toBe(true)
  })

  it('tiene mapa, y la cámara de la vista 3D mira dentro de su imagen', () => {
    type Corners = [number, number][]
    const analysis = read(`../../../frontend/public/results/${OFFICIAL_PAIR_SLUG}/analysis.json`) as {
      georeference?: { corners_lonlat: Corners }
      map_images?: { true_color?: { path: string } }
    }
    expect(analysis.map_images?.true_color?.path).toBeTruthy()
    const corners = analysis.georeference?.corners_lonlat ?? []
    const [lon, lat] = TERRAIN_CAMERA.center
    expect(lon).toBeGreaterThan(Math.min(...corners.map((c) => c[0])))
    expect(lon).toBeLessThan(Math.max(...corners.map((c) => c[0])))
    expect(lat).toBeGreaterThan(Math.min(...corners.map((c) => c[1])))
    expect(lat).toBeLessThan(Math.max(...corners.map((c) => c[1])))
  })
})
