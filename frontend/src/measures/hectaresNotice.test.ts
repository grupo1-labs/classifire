import { describe, expect, it } from 'vitest'

import type { Layer, Unit } from '@/api/types'
import { makeLayer } from '@/viewer/fixtures'

import { INITIAL_NOTICE, nextHectaresNotice } from './hectaresNotice'

function measured(unit: Unit): Layer[] {
  const area = { value: 1, unit, range: null, bound: null }
  const length = { value: 1, unit: unit === 'ha' ? 'm' : 'px', range: null, bound: null } as const
  const measures = { area, perimeter: length, by_level: [], component_count: 1, components: [] }
  return [{ ...makeLayer('burned_area', ['high']), measures }, makeLayer('smoke', [], false)]
}

/** Lo que enseña cada consulta del mismo análisis: si sale el aviso en ella. */
function shown(polls: Layer[][]): boolean[] {
  let state = INITIAL_NOTICE
  return polls.map((layers) => {
    const next = nextHectaresNotice(state, layers)
    state = next.state
    return next.show
  })
}

describe('el aviso "Ahora en hectáreas reales"', () => {
  it('sale cuando las medidas pasan de píxeles a hectáreas, en esa consulta y en ninguna más', () => {
    expect(shown([measured('px2'), measured('px2'), measured('ha'), measured('ha')])).toEqual([
      false,
      false,
      true,
      false,
    ])
  })

  it('sale una sola vez por análisis, aunque vuelva a pasar', () => {
    expect(shown([measured('px2'), measured('ha'), measured('px2'), measured('ha')])).toEqual([
      false,
      true,
      false,
      false,
    ])
  })

  it('no sale si el análisis ya llega en hectáreas (GeoTIFF, escala declarada o un precalculado)', () => {
    expect(shown([measured('ha'), measured('ha')])).toEqual([false, false])
  })

  it('no sale si nada está medido', () => {
    expect(shown([[makeLayer('smoke', [], false)], measured('ha')])).toEqual([false, false])
  })
})
