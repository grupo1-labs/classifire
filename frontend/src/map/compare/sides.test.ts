import { describe, expect, it } from 'vitest'

import type { Background } from '../basemap'
import { compareShortcuts, defaultSides } from './sides'

const ALL: Background[] = ['orthophoto', 'smoke_free', 'true_color', 'swir']

describe('los lados al abrir Comparar', () => {
  it('a la izquierda, el fondo que había; a la derecha, la imagen sin humo', () => {
    expect(defaultSides('orthophoto', ALL)).toEqual({ left: 'orthophoto', right: 'smoke_free' })
    expect(defaultSides('swir', ALL)).toEqual({ left: 'swir', right: 'smoke_free' })
  })

  it('si el fondo ya era la imagen sin humo, a la derecha la ortofoto', () => {
    expect(defaultSides('smoke_free', ALL)).toEqual({ left: 'smoke_free', right: 'orthophoto' })
  })

  it('sin imagen sin humo, a la derecha la True Color', () => {
    expect(defaultSides('orthophoto', ['orthophoto', 'true_color', 'swir'])).toEqual({
      left: 'orthophoto',
      right: 'true_color',
    })
    expect(defaultSides('swir', ['orthophoto', 'true_color', 'swir'])).toEqual({ left: 'swir', right: 'true_color' })
  })

  it('sin ortofoto (sin conexión ni fondo de mapa), la True Color a la derecha de la imagen sin humo', () => {
    expect(defaultSides('smoke_free', ['smoke_free', 'true_color', 'swir'])).toEqual({
      left: 'smoke_free',
      right: 'true_color',
    })
  })

  it('nunca el mismo fondo a los dos lados si el análisis tiene otro', () => {
    expect(defaultSides('true_color', ['orthophoto', 'true_color', 'swir'])).toEqual({
      left: 'true_color',
      right: 'orthophoto',
    })
    expect(defaultSides('true_color', ['true_color', 'swir'])).toEqual({ left: 'true_color', right: 'swir' })
  })

  it('con un solo fondo, el mismo a los dos lados', () => {
    expect(defaultSides('orthophoto', ['orthophoto'])).toEqual({ left: 'orthophoto', right: 'orthophoto' })
  })
})

describe('los dos atajos de Comparar', () => {
  const sidesOf = (available: Background[]) =>
    Object.fromEntries(compareShortcuts(available).map((s) => [s.label, s.sides]))

  it('«True Color | SWIR», las dos imágenes del reto; y «Antes | Ahora», la ortofoto y la imagen sin humo', () => {
    expect(sidesOf(ALL)).toEqual({
      'True Color | SWIR': { left: 'true_color', right: 'swir' },
      'Antes | Ahora': { left: 'orthophoto', right: 'smoke_free' },
    })
  })

  it('sin imagen sin humo, «Ahora» es la True Color', () => {
    expect(sidesOf(['orthophoto', 'true_color', 'swir'])['Antes | Ahora']).toEqual({
      left: 'orthophoto',
      right: 'true_color',
    })
  })

  it('solo los que tiene el análisis', () => {
    expect(Object.keys(sidesOf(['smoke_free', 'true_color', 'swir']))).toEqual(['True Color | SWIR'])
    expect(Object.keys(sidesOf(['orthophoto', 'true_color']))).toEqual(['Antes | Ahora'])
  })
})
