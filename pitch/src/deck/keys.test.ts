import { describe, expect, it } from 'vitest'
import { deckKey } from './keys'

const press = (key: string, extra: Partial<KeyboardEventInit> = {}) => ({ key, repeat: false, ctrlKey: false, metaKey: false, altKey: false, ...extra })

describe('deckKey', () => {
  it('avanza y retrocede con las flechas y con AvPág/RePág, que es lo que mandan los mandos', () => {
    for (const key of ['ArrowRight', 'ArrowDown', 'PageDown', ' ', 'Enter']) expect(deckKey(press(key))).toBe('next')
    for (const key of ['ArrowLeft', 'ArrowUp', 'PageUp', 'Backspace']) expect(deckKey(press(key))).toBe('previous')
    expect(deckKey(press('Home'))).toBe('first')
    expect(deckKey(press('End'))).toBe('last')
  })

  it('con la tecla pulsada no salta más diapositivas: la repetición no hace nada, pero tampoco llega al navegador', () => {
    expect(deckKey(press('PageDown', { repeat: true }))).toBe('swallow')
    expect(deckKey(press('ArrowRight', { repeat: true }))).toBe('swallow')
  })

  it('F5, que mandan algunos mandos, no recarga ni sale de pantalla completa', () => {
    expect(deckKey(press('F5'))).toBe('swallow')
    expect(deckKey(press('F5', { repeat: true }))).toBe('swallow')
  })

  it('las letras valen en mayúscula y en minúscula', () => {
    for (const key of ['f', 'F']) expect(deckKey(press(key))).toBe('fullscreen')
    for (const key of ['c', 'C']) expect(deckKey(press(key))).toBe('free')
    for (const key of ['s', 'S']) expect(deckKey(press(key))).toBe('stats')
  })

  it('deja al navegador los atajos con Ctrl, Alt o Cmd y las demás teclas', () => {
    expect(deckKey(press('ArrowRight', { ctrlKey: true }))).toBeNull()
    expect(deckKey(press('f', { metaKey: true }))).toBeNull()
    expect(deckKey(press('Tab'))).toBeNull()
    expect(deckKey(press('x'))).toBeNull()
  })
})
