import { describe, expect, it } from 'vitest'

import type { GalleryEntry } from '@/gallery/entries'

import { linkFor, openFromLink } from './link'

/** Como en el índice real, el título y la huella no son el `slug`: el enlace va solo por el `slug`. */
function entry(slug: string): GalleryEntry {
  return { slug, title: `Título de ${slug}`, description: '', id: `huella-${slug}`, path: `${slug}/analysis.json` }
}

const gallery = [entry('sierra-oeste-2026-07-24'), entry('sierra-oeste-2026-07-16')]

describe('abrir un resultado por enlace', () => {
  it('?resultado=<slug> abre al cargar el resultado precalculado con ese slug', () => {
    expect(openFromLink('?resultado=sierra-oeste-2026-07-16', gallery)).toEqual({
      url: '/results/sierra-oeste-2026-07-16/analysis.json',
    })
  })

  it('con un slug que no está en la galería lo dice en una línea y no abre nada', () => {
    expect(openFromLink('?resultado=par-oficial', gallery)).toEqual({
      notice: 'No hay ningún análisis «par-oficial»: elige uno de la lista.',
    })
  })

  it('sin galería (no hay índice o no se pudo leer) lo dice sin mandar a una lista vacía', () => {
    expect(openFromLink('?resultado=sierra-oeste-2026-07-24', [])).toEqual({
      notice: 'No se puede abrir «sierra-oeste-2026-07-24»: no hay análisis disponibles.',
    })
  })

  it('sin el parámetro no abre nada ni avisa', () => {
    expect(openFromLink('', gallery)).toEqual({})
    expect(openFromLink('?resultado=', gallery)).toEqual({})
  })

  it('al abrir un resultado de la galería, la dirección pasa a su slug y recargarla abre lo mismo', () => {
    const href = linkFor('https://classifire.eu/', '/results/sierra-oeste-2026-07-16/analysis.json', gallery)
    expect(href).toBe('https://classifire.eu/?resultado=sierra-oeste-2026-07-16')
    expect(openFromLink(new URL(href).search, gallery)).toEqual({
      url: '/results/sierra-oeste-2026-07-16/analysis.json',
    })
  })

  it('al abrir otro resultado, el slug se cambia y el resto de la dirección se queda', () => {
    const href = 'https://classifire.eu/?v=1&resultado=sierra-oeste-2026-07-24#mapa'
    expect(linkFor(href, '/results/sierra-oeste-2026-07-16/analysis.json', gallery)).toBe(
      'https://classifire.eu/?v=1&resultado=sierra-oeste-2026-07-16#mapa',
    )
  })

  it('al abrir un análisis en directo, la dirección pierde el slug', () => {
    const live = '/api/analyses/0123456789abcdef/analysis.json'
    expect(linkFor('http://127.0.0.1:8000/?resultado=sierra-oeste-2026-07-24', live, gallery)).toBe(
      'http://127.0.0.1:8000/',
    )
  })

  it('en la URL pública, sin el parámetro, abre el par oficial si la galería lo tiene', () => {
    const withOfficial = [...gallery, { ...entry('par-oficial'), official: true }]
    expect(openFromLink('', withOfficial, true)).toEqual({ url: '/results/par-oficial/analysis.json' })
    expect(openFromLink('', gallery, true)).toEqual({})
    // En local el ponente sube el par en directo: la app no lo abre sola.
    expect(openFromLink('', withOfficial, false)).toEqual({})
    // El parámetro manda.
    expect(openFromLink('?resultado=sierra-oeste-2026-07-16', withOfficial, true)).toEqual({
      url: '/results/sierra-oeste-2026-07-16/analysis.json',
    })
  })
})
