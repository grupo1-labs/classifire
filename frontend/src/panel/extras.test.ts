import { describe, expect, it } from 'vitest'

import { extraLine, sourcesText } from './extraText'

describe('los extras en la ficha', () => {
  it('mientras está pendiente, el extra sale en gerundio', () => {
    expect(extraLine({ name: 'registration', status: 'pending', reason: null })).toBe('Situando en el mapa…')
    expect(extraLine({ name: 'map_images', status: 'pending', reason: null })).toBe(
      'Preparando las imágenes del mapa…',
    )
    expect(extraLine({ name: 'nearby', status: 'pending', reason: null })).toBe(
      'Midiendo qué hay cerca del frente activo…',
    )
    expect(extraLine({ name: 'urban', status: 'pending', reason: null })).toBe('Marcando la ciudad sobre la imagen…')
    expect(extraLine({ name: 'new_burned_area', status: 'pending', reason: null })).toBe(
      'Midiendo el área nueva desde la escena anterior…',
    )
    expect(extraLine({ name: 'smoke_free', status: 'pending', reason: null })).toBe(
      'Reconstruyendo el suelo bajo el humo…',
    )
  })

  it('si la consulta dejó de esperar, dice que no hay respuesta', () => {
    expect(extraLine({ name: 'registration', status: 'pending', reason: null }, true)).toBe(
      'Situar en el mapa: sin respuesta',
    )
  })

  it('distingue "no aplica" de "ha fallado"', () => {
    expect(
      extraLine({ name: 'urban', status: 'not_applicable', reason: 'necesita la imagen situada en el mapa' }),
    ).toBe('Ciudad: no aplica: necesita la imagen situada en el mapa')
    expect(extraLine({ name: 'registration', status: 'not_applicable', reason: 'sin la caja de la imagen' })).toBe(
      'Situar en el mapa: no aplica: sin la caja de la imagen',
    )
    expect(
      extraLine({ name: 'map_images', status: 'failed', reason: 'ValueError: sin memoria', seconds: 0.3 }),
    ).toBe('Imágenes del mapa: ha fallado: ValueError: sin memoria')
  })

  it('uno hecho dice cuánto tardó o, si pasó de su presupuesto, el aviso', () => {
    expect(extraLine({ name: 'registration', status: 'done', reason: null, seconds: 4.2 })).toBe(
      'Situar en el mapa: hecho en 4,2 s',
    )
    expect(extraLine({ name: 'smoke_free', status: 'done', reason: null, seconds: 2.1 })).toBe(
      'Imagen sin humo: hecho en 2,1 s',
    )
    const slow = 'ha tardado 18,0 s, más que su presupuesto (15 s)'
    expect(extraLine({ name: 'registration', status: 'done', reason: slow, seconds: 18 })).toBe(
      `Situar en el mapa: hecho; ${slow}`,
    )
  })

  it('un extra que la web aún no conoce sale con su nombre del contrato', () => {
    expect(extraLine({ name: 'time_slider', status: 'pending', reason: null })).toBe('time_slider…')
    expect(extraLine({ name: 'time_slider', status: 'not_applicable', reason: null })).toBe('time_slider: no aplica')
  })
})

describe('los datos externos en la ficha', () => {
  it('las fuentes externas permitidas, en castellano', () => {
    expect(sourcesText(['reference_library', 'ems', 'basemap', 'settlements', 'previous_scene'])).toBe(
      'biblioteca de referencia, Copernicus EMS, fondo de mapa, núcleos de población y escena anterior',
    )
    expect(sourcesText(['ems'])).toBe('Copernicus EMS')
    expect(sourcesText([])).toBe('ninguna')
    expect(sourcesText(undefined)).toBe('ninguna')
  })
})
