import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { FIRES, FIRES_LIGHT_SECONDS, cardBox, markOpacity, type FiresFile } from './threeFires'

const read = (path: string) => JSON.parse(readFileSync(new URL(path, import.meta.url), 'utf8')) as unknown

interface Analysis {
  acquisition_date: { value: string }
  georeference: { corners_lonlat: [number, number][] }
  layers: { kind: string; measures?: { area: { value: number; unit: string; range: [number, number] } } }[]
}

const file = read('../../public/fires/fires.json') as FiresFile

describe('las tres marcas', () => {
  it('son los tres pares oficiales, con su sitio, su fecha y su área quemada de los precalculados (tres_incendios.py)', () => {
    expect(file.fires.map((f) => f.slug).sort()).toEqual(['avila-madrid-2026-07-26', 'la-mierla-2026-07-21', 'niebla-2026-08-08'])
    for (const fire of file.fires) {
      const analysis = read(`../../../frontend/public/results/${fire.slug}/analysis.json`) as Analysis
      const area = analysis.layers.find((l) => l.kind === 'burned_area')?.measures?.area
      expect(area?.unit, fire.slug).toBe('ha')
      expect(fire.burned_ha).toBeCloseTo(area!.value, 0)
      expect(fire.burned_range_ha[0]).toBeCloseTo(area!.range[0], 0)
      expect(fire.burned_range_ha[1]).toBeCloseTo(area!.range[1], 0)
      expect(fire.date).toBe(analysis.acquisition_date.value)
      // dentro de su imagen situada
      const lons = analysis.georeference.corners_lonlat.map(([lon]) => lon)
      const lats = analysis.georeference.corners_lonlat.map(([, lat]) => lat)
      expect(fire.lon).toBeGreaterThan(Math.min(...lons))
      expect(fire.lon).toBeLessThan(Math.max(...lons))
      expect(fire.lat).toBeGreaterThan(Math.min(...lats))
      expect(fire.lat).toBeLessThan(Math.max(...lats))
      expect(readFileSync(new URL(`../../public${fire.image}`, import.meta.url)).length).toBeGreaterThan(1000)
    }
  })

  it('dicen las hectáreas redondeadas, a menos del 2 % de las del precalculado', () => {
    expect(FIRES.map((f) => f.slug).sort()).toEqual(file.fires.map((f) => f.slug).sort())
    for (const said of FIRES) {
      const fire = file.fires.find((f) => f.slug === said.slug)!
      const close = (a: number, b: number) => expect(Math.abs(a / b - 1), said.slug).toBeLessThan(0.02)
      close(said.ha, fire.burned_ha)
      close(said.range[0], fire.burned_range_ha[0])
      close(said.range[1], fire.burned_range_ha[1])
    }
  })

  it('se encienden una tras otra, a 0,4 s, en el orden del guion: Ávila-Madrid, Niebla y La Mierla', () => {
    const order = ['avila-madrid-2026-07-26', 'niebla-2026-08-08', 'la-mierla-2026-07-21']
    const starts = order.map((slug) => {
      const index = FIRES.findIndex((f) => f.slug === slug)
      for (let s = 0; s <= FIRES_LIGHT_SECONDS; s += 0.01) if (markOpacity(s / FIRES_LIGHT_SECONDS, index) > 0) return s
      return Infinity
    })
    expect(starts[0]).toBeLessThan(0.02)
    expect(starts[1]! - starts[0]!).toBeCloseTo(0.4, 1)
    expect(starts[2]! - starts[1]!).toBeCloseTo(0.4, 1)
    for (let index = 0; index < FIRES.length; index++) {
      expect(markOpacity(0, index)).toBe(0)
      expect(markOpacity(1, index)).toBeCloseTo(1, 9)
    }
  })

  it('sus tarjetas van en columna a la derecha, de norte a sur, sin pisarse y dentro de la pantalla (16:9 y 4:3)', () => {
    for (const viewport of [
      { width: 1920, height: 1080 },
      { width: 1366, height: 768 },
      { width: 1024, height: 768 },
    ]) {
      const boxes = FIRES.map((_, slot) => cardBox(slot, viewport))
      for (const [slot, box] of boxes.entries()) {
        expect(box.left).toBeGreaterThan(viewport.width * 0.75)
        expect(box.left + box.width).toBeLessThan(viewport.width)
        expect(box.top).toBeGreaterThan(0)
        expect(box.top + box.height).toBeLessThan(viewport.height * 0.95)
        if (slot > 0) expect(box.top).toBeGreaterThan(boxes[slot - 1]!.top + boxes[slot - 1]!.height)
      }
    }
    // de norte a sur, como en el mapa
    const lats = FIRES.map((said) => file.fires.find((f) => f.slug === said.slug)!.lat)
    expect([...lats].sort((a, b) => b - a)).toEqual(lats)
  })
})
