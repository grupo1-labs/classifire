import type { Layer } from '@deck.gl/core'
import type { Map as MapLibreMap } from 'maplibre-gl'
import { describe, expect, it } from 'vitest'

import type { LevelGroup, Zone } from '@/viewer/layers'

import { PathLayer } from '@deck.gl/layers'

import { anchored, DECK_ANCHOR, DECK_GROUP, drawsOnTile, exposeTransform, tileViewport, zonesAt } from './drape'
import { type Tile, tileBox } from './mercator'

describe('el sitio de las capas de deck.gl en la pila de MapLibre', () => {
  it('van debajo del ancla, en su grupo, sin cambiar lo demás de cada capa', () => {
    const fire = new PathLayer({ id: 'fire', data: [], widthMinPixels: 2 })
    const [placed] = anchored([fire])
    expect((placed!.props as { beforeId?: string }).beforeId).toBe(DECK_ANCHOR)
    expect(placed!.id).toBe('fire')
    expect((placed!.props as { widthMinPixels?: number }).widthMinPixels).toBe(2)
    // deck.gl 9.4 llama así al grupo de las capas con `beforeId`: lo busca `drapeDeckLayers`.
    expect(DECK_GROUP).toBe(`deck-layer-group-before:${DECK_ANCHOR}`)
  })
})

describe('la cámara para deck.gl', () => {
  it('deck.gl encuentra en `map.transform` la cámara que MapLibre 6 guarda en `_camera.transform`', () => {
    const camera = { transform: { height: 712, elevation: 0 } }
    const map = { _camera: camera } as unknown as MapLibreMap
    exposeTransform(map)
    expect((map as unknown as { transform: unknown }).transform).toBe(camera.transform)
    camera.transform = { height: 900, elevation: 0 } // MapLibre la cambia: se lee siempre la de ahora
    expect((map as unknown as { transform: unknown }).transform).toBe(camera.transform)
  })
})

describe('la vista de deck.gl de una tesela del relieve', () => {
  it('pone la esquina noroeste de la tesela arriba a la izquierda y la sureste abajo a la derecha', () => {
    const tile: Tile = [10, 499, 386]
    const [west, south, east, north] = tileBox(tile)
    const viewport = tileViewport(tile, 1024, 1024)
    const [nwX, nwY] = viewport.project([west, north])
    const [seX, seY] = viewport.project([east, south])
    expect(nwX).toBeCloseTo(0, 3)
    expect(nwY).toBeCloseTo(0, 3)
    expect(seX).toBeCloseTo(1024, 3)
    expect(seY).toBeCloseTo(1024, 3)
  })
})

/** Una capa de deck.gl con lo que mira el recorte: su caja en lon/lat o, compuesta, sus subcapas. */
const primitive = (bounds: [number[], number[]] | null) =>
  ({ isComposite: false, getBounds: () => bounds }) as unknown as Layer
const composite = (...subLayers: Layer[]) => ({ isComposite: true, getSubLayers: () => subLayers }) as unknown as Layer

describe('qué capas se pintan en cada tesela del relieve', () => {
  /** Una tesela z12 de la Sierra Oeste, de ~7,5 km de lado, y su caja. */
  const tile: Tile = [12, 1996, 1545]
  const [west, south, east, north] = tileBox(tile)
  const inside: [number[], number[]] = [
    [west + 0.01, south + 0.01],
    [west + 0.02, south + 0.02],
  ]

  it('la que tiene datos en la tesela, también si es compuesta', () => {
    expect(drawsOnTile(primitive(inside), tile)).toBe(true)
    expect(drawsOnTile(composite(primitive([[-10, 30], [-9, 31]]), primitive(inside)), tile)).toBe(true)
  })

  it('no la que queda lejos', () => {
    expect(drawsOnTile(primitive([[east + 0.1, north + 0.1], [east + 0.2, north + 0.2]]), tile)).toBe(false)
  })

  it('sí la que queda justo al lado, a menos de 0,003°: su trazo puede entrar en la tesela', () => {
    expect(drawsOnTile(primitive([[east + 0.002, south], [east + 0.01, north]]), tile)).toBe(true)
  })

  it('siempre la que aún no sabe su caja (sin datos calculados), y nunca la compuesta sin nada dentro', () => {
    expect(drawsOnTile(primitive(null), tile)).toBe(true)
    expect(drawsOnTile(composite(primitive(inside), primitive(null)), tile)).toBe(true)
    expect(drawsOnTile(composite(), tile)).toBe(false)
  })
})

/** Una zona de `kind` con su anillo exterior y, si se dan, agujeros. */
function zone(kind: Zone['kind'], outer: [number, number][], ...holes: [number, number][][]): Zone {
  return { polygon: [outer, ...holes], kind, level: 'high', reasons: [] }
}
/** Un cuadrado en lon/lat, de `size` grados, con la esquina suroeste en [lon, lat]. */
const square = ([lon, lat]: [number, number], size: number): [number, number][] => [
  [lon, lat],
  [lon + size, lat],
  [lon + size, lat + size],
  [lon, lat + size],
  [lon, lat],
]
/** Un grupo de niveles con sus zonas, de los que dibuja el mapa de abajo arriba. */
const group = (id: string, zones: Zone[], visible = true) => ({ id, zones, visible }) as unknown as LevelGroup

describe('las zonas bajo el puntero en 3D', () => {
  const burned = zone('burned_area', square([-4.5, 40.3], 0.1), square([-4.46, 40.34], 0.02))
  const fire = zone('active_fire', square([-4.47, 40.31], 0.02))
  /** Un trozo de fuego de ~10 m: más pequeño que un píxel de pantalla. */
  const spark = zone('active_fire', square([-4.3, 40.3], 0.0001))
  const groups = [group('quemado', [burned]), group('fuego', [fire, spark])]

  it('da las zonas que tienen el punto, de arriba abajo: el fuego y lo quemado de debajo', () => {
    expect(zonesAt(groups, [-4.46, 40.32], 30)).toEqual([
      { zone: fire, face: true },
      { zone: burned, face: true },
    ])
  })

  it('un agujero de una zona no es la zona', () => {
    expect(zonesAt(groups, [-4.45, 40.35], 30)).toEqual([])
  })

  it('una zona más pequeña que el puntero se toca por su borde, a menos de la tolerancia', () => {
    expect(zonesAt(groups, [-4.3, 40.3002], 30)).toEqual([{ zone: spark, face: false }])
    expect(zonesAt(groups, [-4.3, 40.301], 30)).toEqual([])
  })

  it('no da las de un grupo apagado', () => {
    const hidden = [group('quemado', [burned], false), group('fuego', [fire])]
    expect(zonesAt(hidden, [-4.46, 40.32], 30)).toEqual([{ zone: fire, face: true }])
  })
})
