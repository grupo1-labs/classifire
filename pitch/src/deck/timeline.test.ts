import { afterEach, describe, expect, it, vi } from 'vitest'
import { animate, blendProgress, frameNow, slideBlendProgress } from './timeline'

describe('frameNow', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('da el instante del fotograma, el mismo para todo lo que se lee en él', () => {
    vi.stubGlobal('document', { timeline: { currentTime: 1234.5 } })
    expect(frameNow()).toBe(1234.5)
    expect(frameNow()).toBe(1234.5)
  })

  it('sin documento, o sin línea de tiempo activa, va con performance.now()', () => {
    const before = performance.now()
    expect(frameNow()).toBeGreaterThanOrEqual(before)
    vi.stubGlobal('document', { timeline: { currentTime: null } })
    expect(frameNow()).toBeGreaterThanOrEqual(before)
  })
})

describe('blendProgress', () => {
  it('va de 0 a 1 en los segundos del fundido, suave en los extremos', () => {
    expect(blendProgress(0, 2)).toBe(0)
    expect(blendProgress(1, 2)).toBe(0.5)
    expect(blendProgress(0.2, 2)).toBeLessThan(0.1)
    expect(blendProgress(3, 2)).toBe(1)
  })

  it('con 0 s es un corte', () => {
    expect(blendProgress(0, 0)).toBe(1)
  })
})

describe('animate', () => {
  const keys = [
    [100, 0],
    [110, 2],
  ] as const

  it('se queda en la primera y en la última clave fuera de su tramo', () => {
    expect(animate(1, keys)).toBe(0)
    expect(animate(500, keys)).toBe(2)
  })

  it('suaviza entre claves', () => {
    expect(animate(105, keys)).toBe(1)
    expect(animate(101, keys)).toBeLessThan(0.2 * 0.5)
  })

  it('desde una clave lineal va a velocidad constante hasta la siguiente, como la órbita de construir.py', () => {
    const pass = [
      [0, -60, 'linear'],
      [240, -50],
    ] as const
    expect(animate(0, pass)).toBe(-60)
    expect(animate(24, pass)).toBeCloseTo(-59)
    expect(animate(120, pass)).toBeCloseTo(-55)
    expect(animate(216, pass)).toBeCloseTo(-51)
    expect(animate(300, pass)).toBe(-50)
  })

  it('desde una clave out sale al doble de la velocidad media y frena hasta pararse en la siguiente', () => {
    const pass = [
      [0, 100, 'out'],
      [240, 160],
    ] as const
    // la media es 0,25 por fotograma: sale a 0,5
    expect(animate(1, pass) - animate(0, pass)).toBeCloseTo(0.5, 2)
    expect(animate(120, pass)).toBeCloseTo(145)
    expect(animate(240, pass) - animate(239, pass)).toBeCloseTo(0, 2)
    expect(animate(300, pass)).toBe(160)
  })
})

describe('slideBlendProgress', () => {
  it('espera quieto los segundos de `hold` y después funde en los de `blend`', () => {
    const slide = { hold: 1, blend: 3 }
    expect(slideBlendProgress(slide, 0.9, 4)).toBe(0)
    expect(slideBlendProgress(slide, 2.5, 4)).toBeCloseTo(0.5)
    expect(slideBlendProgress(slide, 4, 4)).toBe(1)
    expect(slideBlendProgress({}, 2, 4)).toBe(blendProgress(2, 4))
  })
})
