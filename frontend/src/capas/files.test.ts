import { existsSync, readdirSync, readFileSync } from 'node:fs'

import { describe, expect, it } from 'vitest'

import { loadPropagation, loadRoads, loadTimeline, loadWind, precomputedLayerUrls, type Fetch, type WindGrid } from '.'

/** Los archivos que escribe scripts/precalcular_capas_web.py, leídos de public/ como los serviría la web. */
const fromPublic: Fetch = async (url) => {
  const path = `public${url}`
  return existsSync(path) ? new Response(readFileSync(path)) : new Response('', { status: 404 })
}
const PAIRS = readdirSync('public/capas')
const OFFICIAL = ['avila-madrid-2026-07-26', 'la-mierla-2026-07-21', 'niebla-2026-08-08']
/** El `id` del análisis precalculado del par en la galería. */
const analysisId = (slug: string) =>
  (JSON.parse(readFileSync(`public/results/${slug}/analysis.json`, 'utf8')) as { id: string }).id
const STALE = 'Son de otro análisis: se ha regenerado la galería. Pasa `uv run scripts/precalcular_capas_web.py`.'

/** Una malla del viento: un valor de u y otro de v por punto. */
function expectGrid(grid: WindGrid) {
  const points = grid.lats.length * grid.lons.length
  expect(points).toBeGreaterThan(0)
  expect(grid.paso).toBeCloseTo((grid.lons.at(-1)! - grid.lons[0]!) / (grid.lons.length - 1), 4)
  for (const field of [grid.suelo, grid.alto]) {
    expect(field.u).toHaveLength(points)
    expect(field.v).toHaveLength(points)
  }
}

describe('los precalculados de public/capas/ tienen la forma de sus tipos', () => {
  it('están los tres pares oficiales', () => {
    expect([...PAIRS].sort()).toEqual(OFFICIAL)
  })

  it.each(PAIRS)('%s: las carreteras afectadas', async (slug) => {
    const roads = await loadRoads(precomputedLayerUrls(slug).roads, fromPublic)
    expect(Object.keys(roads!).sort()).toEqual(['analysis_id', 'attribution', 'near_active_fire_m', 'roads', 'unnamed'])
    expect(roads!.analysis_id, STALE).toBe(analysisId(slug))
    for (const road of roads!.roads) {
      expect(road.states.length).toBeGreaterThan(0)
      expect(road.ref ?? road.name).toBeTruthy()
      expect(road.geometry.type).toBe('MultiLineString')
      // Lo que lee el mapa: sin ellos, un archivo de antes rompe el mapa entero
      expect(road.course.type).toBe('MultiLineString')
      expect(road.cut.type).toBe('MultiLineString')
      expect(road.at_risk.type).toBe('MultiLineString')
      expect(road.crossings_lonlat.length).toBeLessThanOrEqual(road.crossings)
      const distance = road.active_fire_distance_m
      expect(road.states.includes('near_active_fire')).toBe(distance !== null && distance <= roads!.near_active_fire_m)
    }
  })

  it.each(PAIRS)('%s: el viento', async (slug) => {
    const wind = await loadWind(precomputedLayerUrls(slug).wind, fromPublic)
    expect(Object.keys(wind!).sort()).toEqual(['alto', 'analysis_id', 'fuente', 'lats', 'lons', 'paso', 'suelo', 'utc'])
    expect(wind!.analysis_id, STALE).toBe(analysisId(slug))
    expectGrid(wind!)
  })

  it.each(PAIRS)('%s: la propagación potencial', async (slug) => {
    const p = await loadPropagation(precomputedLayerUrls(slug).propagation, fromPublic)
    if (p === null) return // sin zona de propagación
    const keys = ['analysis_id', 'attribution', 'bands', 'ems_contrast', 'fuel_source', 'hours', 'isochrones', 'k']
    keys.push('new_area_ha', 'reaches_edge', 'seconds', 'settlements', 'start_utc', 'wind', 'zone')
    expect(Object.keys(p).sort()).toEqual(keys)
    expect(p.analysis_id, STALE).toBe(analysisId(slug))
    expect(p.hours).toEqual([3, 6, 12, 24])
    for (const hour of p.hours) {
      const area = p.new_area_ha[String(hour)]!
      expect(area.low).toBeLessThanOrEqual(area.central)
      expect(area.central).toBeLessThanOrEqual(area.high)
      expect(existsSync(`public${p.bands.images[String(hour)]}`)).toBe(true)
      expectGrid(p.wind[String(hour)]!)
    }
    expect(p.isochrones.features.map((f) => f.properties.hours)).toEqual(p.hours)
    expect(p.bands.corners_lonlat).toHaveLength(4)
  })

  it.each(PAIRS)('%s: los días anteriores', async (slug) => {
    const t = await loadTimeline(precomputedLayerUrls(slug).timeline, fromPublic)
    if (t === null) return // solo Ávila-Madrid
    expect(Object.keys(t).sort()).toEqual(['corners_lonlat', 'days', 'lines', 'source'])
    expect(t.days.map((d) => d.date)).toEqual(['2026-07-16', '2026-07-21', '2026-07-23', '2026-07-24'])
    for (const day of t.days) {
      for (const image of Object.values(day.images)) expect(existsSync(`public${image}`)).toBe(true)
      expectGrid(day.wind)
    }
    const kinds = new Set(t.lines.features.map((f) => f.properties.kind))
    expect(kinds).toEqual(new Set(['perimeter', 'active_front']))
  })
})
