import { describe, expect, it } from 'vitest'

import { formatSeconds, timingRows } from './format'

describe('tiempos', () => {
  it('formatea en castellano', () => {
    expect(formatSeconds(6.234)).toBe('6,2 s')
    expect(formatSeconds(0.347)).toBe('0,35 s')
  })

  it('desglosa las cinco etapas en orden con su parte del total', () => {
    const rows = timingRows({ read: 1, scene: 2, detectors: 0.5, measures: 0.5, write: 0, total: 4 })
    expect(rows.map((r) => r.label)).toEqual(['Lectura', 'Escena', 'Detectores', 'Medidas', 'Escritura'])
    expect(rows[1]?.share).toBe(0.5)
  })
})
