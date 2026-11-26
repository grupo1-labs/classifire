import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'

import type { GalleryEntry } from '@/gallery'

import { OpenDialog } from './OpenDialog'

const GALLERY: GalleryEntry[] = [
  { slug: 'niebla', title: 'Niebla (Huelva), 8 ago 2026', description: '', id: 'x', path: 'niebla/analysis.json' },
]

const render = (isStatic: boolean) =>
  renderToStaticMarkup(
    <OpenDialog
      open
      onClose={() => {}}
      gallery={GALLERY}
      selectedUrl={null}
      onOpen={() => {}}
      anchor={{ current: null }}
      dialogRef={{ current: null }}
      isStatic={isStatic}
    />,
  )

describe('abrir un resultado o analizar un par', () => {
  it('en el portátil, los precalculados y el par que se analiza', () => {
    const html = render(false)
    expect(html).toContain('Niebla (Huelva)')
    expect(html).toContain('type="file"')
    expect(html).toContain('ningún dato sale del portátil')
  })

  it('en la web pública (ADR 0005), solo los precalculados, y lo dice', () => {
    const html = render(true)
    expect(html).toContain('Niebla (Huelva)')
    expect(html).not.toContain('type="file"')
    expect(html).toContain('En la versión web se abren los análisis ya hechos')
  })
})
