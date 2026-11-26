import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { BURNED_AREA_FILL, FILL_OPACITY, FIRE_LINES, HATCH, SAVED_ZONES_FILL, SMOKE_HATCH_ALPHA, fillColor } from './mapStyle'
import { fromApp } from '../testing/app'

// Nuestras capas sobre el terreno se pintan como en la app (frontend/src/viewer/ y frontend/src/map/): en la
// transición se funden con ella y no se tiene que notar el cambio.

/** Una constante numérica de un módulo de la app que la presentación no puede importar (usa el alias `@` de la app). */
function appNumber(path: string, name: string): number {
  const source = readFileSync(new URL(`../../../frontend/src/${path}`, import.meta.url), 'utf8')
  const match = new RegExp(`const ${name}(?::[^=]+)? = ([\\d.]+)`).exec(source)
  if (!match) throw new Error(`${name} no está en ${path}`)
  return Number(match[1])
}

describe('el estilo de la app desde el Visor nuevo', () => {
  it('el relleno del área quemada, un tono por nivel, y el de las zonas que se salvaron (styles.ts)', async () => {
    const app = await fromApp<{
      BURNED_AREA_FILL: { color: number[]; alpha: Record<string, number> }
      SAVED_ZONES_FILL: { color: number[]; alpha: number }
      MAP_SMOKE_ALPHA: number
    }>('viewer/styles.ts')
    expect(BURNED_AREA_FILL).toEqual(app.BURNED_AREA_FILL)
    expect(SAVED_ZONES_FILL.color).toEqual(app.SAVED_ZONES_FILL.color)
    expect(SAVED_ZONES_FILL.alpha).toBe(app.SAVED_ZONES_FILL.alpha)
    expect(SMOKE_HATCH_ALPHA).toBe(app.MAP_SMOKE_ALPHA)
  })

  it('los rellenos, con la opacidad con que abre la app (INITIAL_OPACITY de mapControls.ts)', () => {
    expect(FILL_OPACITY).toBe(appNumber('map/mapControls.ts', 'INITIAL_OPACITY'))
  })

  it('el fuego activo de un solo trazo: su línea y su halo (mapLayers.ts)', () => {
    expect(FIRE_LINES.width).toBe(appNumber('map/mapLayers.ts', 'FIRE_LINE_PX'))
    expect(FIRE_LINES.halo.width).toBe(appNumber('map/mapLayers.ts', 'FIRE_HALO_PX'))
    const source = readFileSync(new URL('../../../frontend/src/map/mapLayers.ts', import.meta.url), 'utf8')
    expect(source).toContain(`const FIRE_HALO: [number, number, number, number] = [${FIRE_LINES.halo.rgba.join(', ')}]`)
  })
})

describe('fillColor', () => {
  it('rellena con la opacidad del visor (FILL_ALPHA de styles.ts): nuestras capas van después del tono de la escena', async () => {
    const { FILL_ALPHA } = await fromApp<{ FILL_ALPHA: number }>('viewer/styles.ts')
    expect(fillColor('burned_area')).toBe(`rgb(200 30 110 / ${FILL_ALPHA / 255})`)
  })
})

describe('HATCH', () => {
  it('es la trama del visor: la del humo va en el otro sentido y más fina (HATCH_MAPPING de pattern.ts)', async () => {
    const { HATCH_MAPPING } = await fromApp<{
      HATCH_MAPPING: Record<'hatch' | 'smoke', { angle: number; strokeWidth: number; gap: number }>
    }>('viewer/pattern.ts')
    const spec = ({ angle, strokeWidth, gap }: { angle: number; strokeWidth: number; gap: number }) => ({ angle, strokeWidth, gap })
    // layers.ts: la trama `smoke` es la de la zona potencialmente oculta; las demás capas, la `hatch`
    expect(HATCH.burned_area).toEqual(spec(HATCH_MAPPING.hatch))
    expect(HATCH.active_fire).toEqual(spec(HATCH_MAPPING.hatch))
    expect(HATCH.smoke).toEqual(spec(HATCH_MAPPING.smoke))
  })
})
