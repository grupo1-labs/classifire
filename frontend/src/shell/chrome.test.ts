// @vitest-environment jsdom
import { describe, expect, it } from 'vitest'

import { applyChrome, chromeFor } from './chrome'

describe('lo que la interfaz tapa del mapa (`--cromo-*`)', () => {
  it('en el ordenador: las fichas arriba, el carril a la izquierda, la columna a la derecha y el pie abajo', () => {
    expect(chromeFor({ mobile: false, chipsBottom: 82, headerBottom: 46, sheet: 0, inspector: 0 })).toEqual({
      top: 92,
      right: 388,
      bottom: 76,
      left: 56,
      legendRight: 494,
      legendBottom: 36,
      belowChips: 92,
      barBottom: 46,
      blockBottom: 36,
      timeline: 0,
    })
    // Con las fichas en dos filas, todo lo de debajo baja con ellas.
    expect(chromeFor({ mobile: false, chipsBottom: 112, headerBottom: 46, sheet: 0, inspector: 0 }).top).toBe(122)
  })

  it('en el móvil: la cabecera arriba, el carril a la derecha y la hoja (con la ficha, si la hay) abajo', () => {
    expect(chromeFor({ mobile: true, chipsBottom: 0, headerBottom: 120, sheet: 168, inspector: 300 })).toEqual({
      top: 120,
      right: 56,
      bottom: 476,
      left: 0,
      legendRight: 62,
      legendBottom: 176,
      belowChips: 128,
      barBottom: 120,
      blockBottom: 176,
      timeline: 0,
    })
  })

  it('con la línea de tiempo, en el ordenador, la leyenda sube encima de ella, y el bloque sigue sobre el pie', () => {
    expect(chromeFor({ mobile: false, chipsBottom: 82, headerBottom: 46, sheet: 0, inspector: 0, timeline: 72 })).toEqual({
      top: 92,
      right: 388,
      bottom: 156,
      left: 56,
      legendRight: 494,
      legendBottom: 116,
      belowChips: 92,
      barBottom: 46,
      blockBottom: 36,
      timeline: 80,
    })
  })

  it('con la línea de tiempo, en el móvil, va sobre la hoja, y la ficha encima de ella; el carril no se mueve', () => {
    expect(chromeFor({ mobile: true, chipsBottom: 0, headerBottom: 120, sheet: 168, inspector: 300, timeline: 38 })).toEqual({
      top: 120,
      right: 56,
      bottom: 522,
      left: 0,
      legendRight: 62,
      legendBottom: 176,
      belowChips: 128,
      barBottom: 120,
      blockBottom: 176,
      timeline: 46,
    })
  })

  it('las pone en `:root` en px y avisa con el evento `cromo` solo si cambian', () => {
    const root = document.documentElement
    let events = 0
    window.addEventListener('cromo', () => events++)
    const chrome = chromeFor({ mobile: false, chipsBottom: 82, headerBottom: 46, sheet: 0, inspector: 0 })
    applyChrome(chrome)
    expect(root.style.getPropertyValue('--cromo-arriba')).toBe('92px')
    expect(root.style.getPropertyValue('--cromo-derecha')).toBe('388px')
    expect(root.style.getPropertyValue('--leyenda-abajo')).toBe('36px')
    expect(root.style.getPropertyValue('--bajo-fichas')).toBe('92px')
    expect(root.style.getPropertyValue('--bloque-abajo')).toBe('36px')
    expect(root.style.getPropertyValue('--tiempo-alto')).toBe('0px')
    expect(events).toBe(1)
    applyChrome({ ...chrome })
    expect(events).toBe(1)
    applyChrome({ ...chrome, top: 122 })
    expect(events).toBe(2)
  })
})
