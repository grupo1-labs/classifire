import { describe, expect, it } from 'vitest'

import type { Analysis, ContextLayer } from '@/api/types'

import { availableContextKinds, contextLayers } from './context'
import { makeAnalysis, makeContextLayer } from './fixtures'
import { CONTEXT_PATTERN, HATCH_MAPPING } from './pattern'
import { DATA_COLOR, DATA_FILL } from './styles'

const withContext = (...layers: ContextLayer[]): Analysis => ({ ...makeAnalysis(), context_layers: layers })

describe('las capas de contexto', () => {
  it('cada una encendida se dibuja con su trama y su línea, en el color que mide la prueba de daltonismo, y sin tooltip', () => {
    const analysis = withContext(makeContextLayer('urban'), makeContextLayer('water'))
    const layers = contextLayers(analysis, 'pixel', { water: true, urban: true })
    expect(layers.map((l) => l.id)).toEqual(['context-water-pixel', 'context-urban-pixel'])
    for (const [layer, kind] of layers.map((l, i) => [l, (['water', 'urban'] as const)[i]!] as const)) {
      const props = layer.props as unknown as Record<string, unknown>
      expect(props.data).toEqual(makeContextLayer(kind).pixel!.coordinates)
      expect(props.getFillColor).toEqual([...DATA_COLOR[kind], DATA_FILL[kind].alpha])
      expect(props.getLineColor).toEqual([...DATA_COLOR[kind], 255])
      expect(props.fillPatternEnabled).toBe(true)
      expect(props.fillPatternMapping).toBe(CONTEXT_PATTERN)
      expect((props.getFillPattern as () => string)()).toBe(kind)
      expect(props.pickable).toBe(false)
    }
  })

  it('el agua, con puntos, y la ciudad, con una cuadrícula: ninguna es una de las rayas de los niveles, del humo o de las zonas que se salvaron', () => {
    const types = Object.values(CONTEXT_PATTERN).map((pattern) => pattern.type)
    expect(types).toEqual(['dots', 'cross-hatch'])
    expect(Object.values(HATCH_MAPPING).map((pattern) => pattern.type)).not.toContain('dots')
    expect(Object.values(HATCH_MAPPING).map((pattern) => pattern.type)).not.toContain('cross-hatch')
  })

  it('solo las encendidas: apagadas no hay capa, así que no se teselan hasta que se encienden', () => {
    const analysis = withContext(makeContextLayer('water'), makeContextLayer('urban'))
    expect(contextLayers(analysis, 'lonlat', { urban: true }).map((l) => l.id)).toEqual(['context-urban-lonlat'])
    expect(contextLayers(analysis, 'lonlat', { water: false, urban: false })).toEqual([])
  })

  it('las que aplican, en el orden de «Capas»: sin la capa, si no aplica o sin sus polígonos en ese espacio, ni capa ni interruptor', () => {
    const placed = withContext(makeContextLayer('urban'), makeContextLayer('water'))
    expect(availableContextKinds(placed, 'pixel')).toEqual(['water', 'urban'])
    // Un análisis guardado antes del contrato 1.9.0 no trae `context_layers`.
    expect(availableContextKinds(makeAnalysis(), 'pixel')).toEqual([])
    // Sin la imagen situada, la ciudad no aplica; el agua sale de la propia imagen, en píxeles y no en el mapa.
    const unplaced = withContext(makeContextLayer('water', { lonlat: false }), makeContextLayer('urban', { ok: false }))
    expect(availableContextKinds(unplaced, 'pixel')).toEqual(['water'])
    expect(availableContextKinds(unplaced, 'lonlat')).toEqual([])
    expect(contextLayers(unplaced, 'lonlat', { water: true, urban: true })).toEqual([])
  })
})
