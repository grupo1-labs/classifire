import { describe, expect, it } from 'vitest'

import type { Propagation, Timeline } from '@/capas'

import { stepLabel, timelineSteps } from './steps'

/** Los días anteriores de Ávila-Madrid: 16, 21, 23 y 24 jul. */
const DAYS = { days: ['2026-07-16', '2026-07-21', '2026-07-23', '2026-07-24'].map((date) => ({ date })) } as Timeline
/** La propagación desde el par, a 3, 6, 12 y 24 h. */
const MODEL = { hours: [3, 6, 12, 24] } as Propagation

describe('los pasos de la línea de tiempo', () => {
  it('los días observados, el par y las horas modeladas desde él, en ese orden', () => {
    const steps = timelineSteps(DAYS, MODEL, '2026-07-26')
    expect(steps.map((s) => stepLabel(s, '2026-07-26'))).toEqual([
      '16 JUL',
      '21 JUL',
      '23 JUL',
      '24 JUL',
      '26 JUL',
      '+3 H',
      '+6 H',
      '+12 H',
      '+24 H',
    ])
    expect(steps[4]).toEqual({ kind: 'image' })
    expect(steps[0]).toEqual({ kind: 'day', day: '2026-07-16' })
    expect(steps[8]).toEqual({ kind: 'model', hours: 24 })
  })

  it('sin días anteriores (Niebla y La Mierla), el par y lo modelado; sin nada, no hay línea de tiempo', () => {
    expect(timelineSteps(null, MODEL, '2026-08-08').map((s) => stepLabel(s, '2026-08-08'))).toEqual([
      '08 AGO',
      '+3 H',
      '+6 H',
      '+12 H',
      '+24 H',
    ])
    expect(timelineSteps(null, null, '2026-08-08')).toEqual([])
  })

  it('un día que no es anterior a la imagen no es un paso observado', () => {
    const later = { days: [{ date: '2026-07-24' }, { date: '2026-07-27' }] } as Timeline
    expect(timelineSteps(later, null, '2026-07-26')).toEqual([{ kind: 'day', day: '2026-07-24' }, { kind: 'image' }])
  })

  it('sin fecha de la imagen, el par se llama «imagen»', () => {
    expect(stepLabel({ kind: 'image' }, null)).toBe('IMAGEN')
  })
})
