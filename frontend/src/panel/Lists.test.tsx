import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'

import type { Analysis } from '@/api/types'
import { makeAnalysis } from '@/viewer/fixtures'

import { Lists } from './Lists'

const show = (analysis: Analysis) =>
  renderToStaticMarkup(
    <Lists
      analysis={analysis}
      zones={[]}
      underSmoke={[]}
      tab="settlements"
      onTab={() => {}}
      selection={null}
      onSelect={() => {}}
    />,
  )

describe('la pestaña de núcleos, mientras no los hay', () => {
  it('mientras su extra se ejecuta, lo dice; si ha fallado o no aplica, por qué', () => {
    const withExtra = (status: 'pending' | 'failed' | 'not_applicable', reason: string | null): Analysis => ({
      ...makeAnalysis(),
      external_sources: ['settlements'],
      extras: [{ name: 'nearby', status, reason, seconds: null }],
    })
    expect(show(withExtra('pending', null))).toContain('Midiendo qué hay cerca del frente activo…')
    expect(show(withExtra('failed', 'no hay núcleos de la zona'))).toContain('Ha fallado: no hay núcleos de la zona')
    expect(show(withExtra('not_applicable', 'necesita georreferencia'))).toContain('No aplica: necesita georreferencia')
  })

  it('sin permiso para los datos externos, lo dice', () => {
    expect(show(makeAnalysis())).toContain('Sin núcleos: el análisis no tiene permiso para los datos externos.')
  })
})
