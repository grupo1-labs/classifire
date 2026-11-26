import type { FilterSpecification, Map as MapLibreMap, MapLayerMouseEvent } from 'maplibre-gl'
import { Marker } from 'maplibre-gl'
import { useEffect, useRef, useState } from 'react'

import type { AffectedRoad } from '@/capas'

import { DECK_ANCHOR } from './drape'
import { labelPixelRatio } from './labels'
import { FIRST_MARK_LAYER, NEARBY_LAYERS, ROAD_SHIELDS } from './NearbyMarks'

/** Las capas de las carreteras afectadas (la maqueta del cliente final): debajo del fuego activo, su recorrido
 *  en gris, lo cortado en amarillo discontinuo y lo que está en riesgo en amarillo continuo, cada uno con su halo;
 *  encima, el brillo de la elegida; y con las marcas, el escudo con el código (`ROAD_SHIELDS`, entre los rótulos de los
 *  núcleos) y el de la elegida. */
export const ROAD_LAYERS = {
  courseHalo: 'roads-course-halo',
  course: 'roads-course',
  halo: 'roads-halo',
  line: 'roads-line',
  risk: 'roads-risk',
  selection: 'roads-selection',
  shields: ROAD_SHIELDS,
  focusShield: 'roads-focus-shield',
} as const
const SOURCE = 'roads'
const MARKS = 'roads-marks'
/** El amarillo de las carreteras afectadas, el de la maqueta. */
export const ROAD_COLOR = '#ffd400'
/** El gris del recorrido de una carretera afectada: se ve sobre la ortofoto sin competir con lo cortado. */
export const ROAD_COURSE_COLOR = '#c9cfd4'
/** Las líneas que se ven: las que se encienden, se apagan y se atenúan a la vez. */
const LINE_LAYERS = [ROAD_LAYERS.courseHalo, ROAD_LAYERS.course, ROAD_LAYERS.halo, ROAD_LAYERS.line, ROAD_LAYERS.risk]
/** Las que se pueden pulsar para elegir la carretera. */
const PICKABLE = [ROAD_LAYERS.course, ROAD_LAYERS.line, ROAD_LAYERS.risk]
/** Lo cortado va a trozos, porque se lee como una vía interrumpida; lo que está en riesgo, continuo (4 nov). */
export const ROAD_PAINT = {
  cut: { 'line-color': ROAD_COLOR, 'line-width': 3, 'line-dasharray': [1.6, 1.2] },
  risk: { 'line-color': ROAD_COLOR, 'line-width': 3 },
} as const
const ACCENT = '#2fc4cf'
const SHIELD_FONT = '600 11px "IBM Plex Mono"'
/** Por debajo de este ancho, el móvil: los escudos de las seis primeras, como la maqueta. */
const MOBILE = '(max-width: 899px)'
const MOBILE_SHIELDS = 6

/** El escudo de una carretera: su código en negro sobre amarillo, con un borde oscuro; elegida, con el del acento
 *  (`iconoEscudo()` de la maqueta). */
function shield(ref: string, focus: boolean): ImageData {
  const probe = document.createElement('canvas').getContext('2d')!
  probe.font = SHIELD_FONT
  const [w, h, b] = [Math.ceil(probe.measureText(ref).width + 11), 18, focus ? 3 : 1]
  const dpr = labelPixelRatio()
  const c = document.createElement('canvas')
  c.width = Math.ceil((w + 2 * b) * dpr)
  c.height = Math.ceil((h + 2 * b) * dpr)
  const x = c.getContext('2d')!
  x.scale(dpr, dpr)
  x.fillStyle = focus ? ACCENT : 'rgba(0, 0, 0, 0.6)'
  x.fillRect(0, 0, w + 2 * b, h + 2 * b)
  x.fillStyle = ROAD_COLOR
  x.fillRect(b, b, w, h)
  x.font = SHIELD_FONT
  x.fillStyle = '#111111'
  x.textBaseline = 'middle'
  x.fillText(ref, b + 5.5, b + h / 2 + 0.5)
  return x.getImageData(0, 0, c.width, c.height)
}

/** Las líneas de las carreteras, en una fuente: de cada una, su recorrido, lo cortado y lo que está en riesgo
 *  (`kind`), sin lo vacío. La carretera `i` de la lista lleva `i`. */
export function roadFeatures(roads: AffectedRoad[]): GeoJSON.FeatureCollection {
  const parts = [
    ['course', (road: AffectedRoad) => road.course],
    ['cut', (road: AffectedRoad) => road.cut],
    ['risk', (road: AffectedRoad) => road.at_risk],
  ] as const
  return {
    type: 'FeatureCollection',
    features: parts.flatMap(([kind, lines]) =>
      roads.flatMap((road, i): GeoJSON.Feature[] =>
        lines(road).coordinates.length ? [{ type: 'Feature', properties: { i, kind }, geometry: lines(road) }] : [],
      ),
    ),
  }
}

/** Las carreteras afectadas en el mapa. `map`: el mapa ya cargado, o null. `on`: «Carreteras afectadas», en «Capas».
 *  `opacity`: en un día anterior, tenues (`roadOpacity`). Lo elegido (`selected`) brilla, con su escudo y la retícula,
 *  aunque estén apagadas. Pulsar el escudo o el tramo la elige (`onPick`). El tramo va debajo del fuego activo (el
 *  ancla de deck.gl). */
export function useRoadMarks(
  map: MapLibreMap | null,
  roads: AffectedRoad[] | null,
  on: boolean,
  opacity: number,
  selected: number | null,
  onPick: (index: number) => void,
): void {
  const pick = useRef(onPick)
  useEffect(() => {
    pick.current = onPick
  })
  const [lines, setLines] = useState<MapLibreMap | null>(null)
  const [marks, setMarks] = useState<MapLibreMap | null>(null)

  // El tramo, el halo, los cortes y el brillo de la elegida, en cuanto llegan las carreteras.
  useEffect(() => {
    if (!map || !roads?.length) return
    map.addSource(SOURCE, { type: 'geojson', data: roadFeatures(roads) })
    const kind = (k: string): FilterSpecification => ['==', ['get', 'kind'], k]
    const layout = { 'line-cap': 'round', 'line-join': 'round' } as const
    const beneath = map.getLayer(DECK_ANCHOR) ? DECK_ANCHOR : undefined
    const line = (id: string, filter: FilterSpecification, paint: object, cap: 'round' | 'butt' = 'round') =>
      map.addLayer({ id, type: 'line', source: SOURCE, filter, layout: { ...layout, 'line-cap': cap }, paint }, beneath)
    // El recorrido, gris y fino; encima, lo afectado con su halo: lo cortado, discontinuo (sin el redondeo de los
    // extremos, que tapaba los huecos), y lo que está en riesgo, continuo.
    line(ROAD_LAYERS.courseHalo, kind('course'), { 'line-color': 'rgba(0, 0, 0, 0.45)', 'line-width': 4 })
    line(ROAD_LAYERS.course, kind('course'), { 'line-color': ROAD_COURSE_COLOR, 'line-width': 1.8 })
    line(ROAD_LAYERS.halo, ['!=', ['get', 'kind'], 'course'], { 'line-color': 'rgba(0, 0, 0, 0.55)', 'line-width': 6 })
    line(ROAD_LAYERS.line, kind('cut'), ROAD_PAINT.cut, 'butt')
    line(ROAD_LAYERS.risk, kind('risk'), ROAD_PAINT.risk)
    // El brillo de la elegida, encima del fuego y debajo de las marcas.
    const marksBelow = map.getLayer(FIRST_MARK_LAYER) ? FIRST_MARK_LAYER : undefined
    map.addLayer(
      {
        id: ROAD_LAYERS.selection,
        type: 'line',
        source: SOURCE,
        filter: ['==', ['get', 'i'], -1],
        layout,
        paint: { 'line-color': ACCENT, 'line-width': 9, 'line-opacity': 0.55, 'line-blur': 2 },
      },
      marksBelow,
    )
    setLines(map)
    const choose = (e: MapLayerMouseEvent) => {
      const i = e.features?.[0]?.properties?.i
      if (typeof i === 'number') pick.current(i)
    }
    const pointer = () => (map.getCanvas().style.cursor = 'pointer')
    const plain = () => (map.getCanvas().style.cursor = '')
    for (const id of PICKABLE) {
      map.on('click', id, choose)
      map.on('mouseenter', id, pointer)
      map.on('mouseleave', id, plain)
    }
    return () => {
      setLines(null)
      for (const id of PICKABLE) {
        map.off('click', id, choose)
        map.off('mouseenter', id, pointer)
        map.off('mouseleave', id, plain)
      }
      if (!map.style) return
      for (const id of [ROAD_LAYERS.selection, ...LINE_LAYERS]) if (map.getLayer(id)) map.removeLayer(id)
      if (map.getSource(SOURCE)) map.removeSource(SOURCE)
    }
  }, [map, roads])

  // Los escudos, con su fuente: entre los rótulos de los núcleos (los de los tres primeros, encima), apartándose por
  // su puesto en la lista (las que pasan junto al fuego activo, primero). Solo las que tienen código.
  useEffect(() => {
    if (!map || !roads?.length) return
    let open = true
    const mobile = window.matchMedia?.(MOBILE).matches ?? false
    void Promise.resolve(document.fonts?.load(SHIELD_FONT)).finally(() => {
      if (!open || !map.style) return
      const features: GeoJSON.Feature[] = roads.flatMap((road, i) => {
        if (!road.ref || (mobile && i >= MOBILE_SHIELDS)) return []
        const image = `road-shield-${i}`
        if (map.hasImage(image)) map.removeImage(image)
        map.addImage(image, shield(road.ref, false), { pixelRatio: labelPixelRatio() })
        if (map.hasImage(`${image}-focus`)) map.removeImage(`${image}-focus`)
        map.addImage(`${image}-focus`, shield(road.ref, true), { pixelRatio: labelPixelRatio() })
        return [
          {
            type: 'Feature',
            geometry: { type: 'Point', coordinates: road.label_lonlat },
            properties: { i, shield: image, focus: `${image}-focus` },
          },
        ]
      })
      map.addSource(MARKS, { type: 'geojson', data: { type: 'FeatureCollection', features } })
      const flat = { 'icon-rotation-alignment': 'viewport', 'icon-pitch-alignment': 'viewport' } as const
      map.addLayer(
        {
          id: ROAD_LAYERS.shields,
          type: 'symbol',
          source: MARKS,
          layout: {
            ...flat,
            'icon-image': ['get', 'shield'],
            'icon-allow-overlap': false,
            'icon-padding': 2,
            'symbol-sort-key': ['get', 'i'],
          },
        },
        map.getLayer(NEARBY_LAYERS.labelsFirst) ? NEARBY_LAYERS.labelsFirst : undefined,
      )
      map.addLayer({
        id: ROAD_LAYERS.focusShield,
        type: 'symbol',
        source: MARKS,
        filter: ['==', ['get', 'i'], -1],
        layout: { ...flat, 'icon-image': ['get', 'focus'], 'icon-allow-overlap': true, 'icon-ignore-placement': true },
      })
      setMarks(map)
    })
    const choose = (e: MapLayerMouseEvent) => {
      const i = e.features?.[0]?.properties?.i
      if (typeof i === 'number') pick.current(i)
    }
    const pointer = () => (map.getCanvas().style.cursor = 'pointer')
    const plain = () => (map.getCanvas().style.cursor = '')
    for (const id of [ROAD_LAYERS.shields, ROAD_LAYERS.focusShield]) {
      map.on('click', id, choose)
      map.on('mouseenter', id, pointer)
      map.on('mouseleave', id, plain)
    }
    return () => {
      open = false
      setMarks(null)
      for (const id of [ROAD_LAYERS.shields, ROAD_LAYERS.focusShield]) {
        map.off('click', id, choose)
        map.off('mouseenter', id, pointer)
        map.off('mouseleave', id, plain)
      }
      if (!map.style) return
      for (const id of [ROAD_LAYERS.focusShield, ROAD_LAYERS.shields]) if (map.getLayer(id)) map.removeLayer(id)
      if (map.getSource(MARKS)) map.removeSource(MARKS)
    }
  }, [map, roads])

  // Lo que se ve y lo elegido.
  useEffect(() => {
    if (!map || !roads?.length) return
    let reticle: Marker | null = null
    const show = (id: string, visible: boolean) =>
      map.getLayer(id) && map.setLayoutProperty(id, 'visibility', visible ? 'visible' : 'none')
    if (lines === map) {
      for (const id of LINE_LAYERS) {
        show(id, on)
        map.setPaintProperty(id, 'line-opacity', opacity)
      }
      map.setFilter(ROAD_LAYERS.selection, ['==', ['get', 'i'], selected ?? -1])
    }
    if (marks === map) {
      show(ROAD_LAYERS.shields, on)
      map.setPaintProperty(ROAD_LAYERS.shields, 'icon-opacity', opacity)
      map.setFilter(ROAD_LAYERS.focusShield, ['==', ['get', 'i'], selected ?? -1])
    }
    const chosen = selected !== null ? roads[selected] : undefined
    if (chosen) {
      const element = document.createElement('div')
      element.className = 'map-reticle'
      element.innerHTML = '<i></i><i></i><i></i><i></i>'
      reticle = new Marker({ element, opacityWhenCovered: '1' }).setLngLat(chosen.label_lonlat).addTo(map)
    }
    return () => {
      reticle?.remove()
    }
  }, [map, roads, lines, marks, on, opacity, selected])
}

/** Los puntos de una carretera, para encuadrarla (`roadBox`): los de lo afectado, sin su recorrido. */
export const roadPoints = (road: AffectedRoad) => road.geometry.coordinates.flat()
