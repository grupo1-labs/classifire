import { describe, expect, it } from 'vitest'

import { parseScale } from './scale'

describe('parseScale', () => {
  it('vacío es sin escala', () => expect(parseScale('  ')).toEqual({}))
  it('admite coma decimal', () => expect(parseScale('10,5')).toEqual({ value: 10.5 }))

  // El rango es el que publica la API en su OpenAPI, de 1 a 1000 m/px, y el error dice lo mismo que la API.
  it('admite los extremos del rango', () => {
    expect(parseScale('1')).toEqual({ value: 1 })
    expect(parseScale('1000')).toEqual({ value: 1000 })
  })
  it('rechaza lo que queda fuera, o no es un número, con el texto de la API', () => {
    for (const text of ['0,5', '5000', '0', 'abc']) {
      expect(parseScale(text)).toEqual({ error: 'Los metros por píxel deben ser un número entre 1 y 1000.' })
    }
  })
})
