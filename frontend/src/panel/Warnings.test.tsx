import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'

import type { SmokeDirection } from '@/api/types'

import { Warnings } from './Warnings'

/** El consenso del 24 jul con `cb-por-defecto`; las plumas no cambian la frase. */
const JUL24: SmokeDirection = { toward_deg: 58.671360258703984, uncertainty_deg: 30, reference: 'image', plumes: [] }

describe('el panel de avisos dice la dirección del humo', () => {
  it('en palabras, con su incertidumbre y su referencia', () => {
    const html = renderToStaticMarkup(<Warnings warnings={[]} smokeDirection={JUL24} />)
    expect(html).toContain('Humo hacia el NE (±30°, respecto a la imagen): viento en altura del SO')
  })

  it('sin dirección, una frase neutra: el porqué lo da el aviso de la capa de humo', () => {
    const html = renderToStaticMarkup(<Warnings warnings={[]} smokeDirection={null} />)
    expect(html).toContain('Sin dirección del humo')
    expect(html).not.toContain('Sin pluma clara')
  })

  it('un análisis sin el campo (1.0.0) no dice nada de la dirección', () => {
    expect(renderToStaticMarkup(<Warnings warnings={[]} />)).not.toContain('dirección del humo')
    expect(renderToStaticMarkup(<Warnings warnings={[]} />)).not.toContain('Humo hacia')
  })
})
