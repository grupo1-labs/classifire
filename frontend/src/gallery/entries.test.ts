import { describe, expect, it } from 'vitest'

import { entryUrl, findOfficial, loadGallery, type GalleryEntry } from './entries'

const entry: GalleryEntry = { slug: 'a', title: 'A', description: '', id: 'abc', path: 'a/analysis.json' }

describe('galería', () => {
  it('lee el índice de los resultados precalculados', async () => {
    const entries = await loadGallery(async (url) => {
      expect(url).toBe('/results/index.json')
      return new Response(JSON.stringify({ results: [entry] }))
    })
    expect(entries).toEqual([entry])
    expect(entryUrl(entry)).toBe('/results/a/analysis.json')
  })

  it('sin índice, galería vacía', async () => {
    expect(await loadGallery(async () => new Response('', { status: 404 }))).toEqual([])
  })

  it('encuentra el par oficial principal: el primero marcado', async () => {
    const official = (slug: string): GalleryEntry => ({ ...entry, slug, official: true })
    const pairs = [official('avila-madrid-2026-07-26'), official('niebla-2026-08-08')]
    expect(findOfficial([entry, ...pairs])).toBe(pairs[0])
    // Un índice sin la marca no tiene ninguno.
    const old = await loadGallery(async () => new Response(JSON.stringify({ results: [entry] })))
    expect(findOfficial(old)).toBeUndefined()
  })
})
