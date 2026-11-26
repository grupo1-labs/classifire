import { describe, expect, it } from 'vitest'

import { REASON_TEXT, zoneText } from './tooltip'

describe('texto de una zona', () => {
  it('dice la capa y el nivel en castellano', () => {
    expect(zoneText({ kind: 'burned_area', level: 'nominal', reasons: [] })).toBe('Área quemada · Posible')
  })

  it('añade los motivos', () => {
    const text = zoneText({ kind: 'active_fire', level: 'low', reasons: ['clipped'] })
    expect(text).toContain('Fuego activo · Bajo')
    expect(text).toContain('recortado a 255')
  })

  it('cada motivo de la lista cerrada tiene su texto', () => {
    for (const text of Object.values(REASON_TEXT)) expect(text.length).toBeGreaterThan(5)
  })

  it('el crecimiento no dice que su semilla sea segura: también crece desde un 255 sin firma propia', () => {
    const text = zoneText({ kind: 'active_fire', level: 'nominal', reasons: ['growth_only'] })
    expect(text).toBe('Fuego activo · Medio\n· solo por crecimiento desde una semilla, sin firma propia')
  })

  it('explica lo que añade el cierre de huecos: nombra el cierre, no el tamaño del hueco, que depende de la escala', () => {
    const text = zoneText({ kind: 'burned_area', level: 'nominal', reasons: ['gap_filled'] })
    expect(text).toBe('Área quemada · Posible\n· añadido al cerrar huecos pequeños (cierre de 40 m)')
  })
})
