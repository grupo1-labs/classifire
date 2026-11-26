import { describe, expect, it } from 'vitest'

import { curtainAfterKey, curtainAtPointer, curtainCut } from './curtain'

describe('el recorte con la cortina', () => {
  it('el segundo mapa se ve desde la cortina hasta el borde derecho, en px enteros', () => {
    expect(curtainCut(0.5, 1600)).toEqual({ x: 800, clipPath: 'inset(0 0 0 800px)' })
    expect(curtainCut(0.5, 1601)).toEqual({ x: 801, clipPath: 'inset(0 0 0 801px)' })
    expect(curtainCut(0.3, 1910)).toEqual({ x: 573, clipPath: 'inset(0 0 0 573px)' })
  })
})

describe('la cortina con el ratón o el dedo', () => {
  const box = { left: 100, width: 1000 }

  it('queda donde está el puntero, en fracción del ancho del mapa', () => {
    expect(curtainAtPointer(300, box)).toBeCloseTo(0.2)
    expect(curtainAtPointer(1050, box)).toBeCloseTo(0.95)
  })

  it('no sale del 5 al 95 % del ancho', () => {
    expect(curtainAtPointer(110, box)).toBe(0.05)
    expect(curtainAtPointer(0, box)).toBe(0.05)
    expect(curtainAtPointer(1080, box)).toBe(0.95)
    expect(curtainAtPointer(4000, box)).toBe(0.95)
  })
})

describe('la cortina con el teclado, con el asa enfocada, como la del visor', () => {
  it('← y ↓ la mueven un 5 % a la izquierda; → y ↑, a la derecha', () => {
    expect(curtainAfterKey(0.5, 'ArrowLeft')).toBeCloseTo(0.45)
    expect(curtainAfterKey(0.5, 'ArrowDown')).toBeCloseTo(0.45)
    expect(curtainAfterKey(0.5, 'ArrowRight')).toBeCloseTo(0.55)
    expect(curtainAfterKey(0.5, 'ArrowUp')).toBeCloseTo(0.55)
  })

  it('Inicio y Fin la llevan a cada borde', () => {
    expect(curtainAfterKey(0.5, 'Home')).toBe(0.05)
    expect(curtainAfterKey(0.5, 'End')).toBe(0.95)
  })

  it('tampoco sale del 5 al 95 %', () => {
    expect(curtainAfterKey(0.07, 'ArrowLeft')).toBe(0.05)
    expect(curtainAfterKey(0.93, 'ArrowRight')).toBe(0.95)
  })

  it('las demás teclas no son suyas', () => {
    expect(curtainAfterKey(0.5, 'PageUp')).toBeNull()
    expect(curtainAfterKey(0.5, 'c')).toBeNull()
  })
})
