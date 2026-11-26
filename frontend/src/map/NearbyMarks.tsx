import {
  type ExpressionSpecification,
  type FilterSpecification,
  type GeoJSONSource,
  type Map as MapLibreMap,
  type MapLayerMouseEvent,
  Marker,
} from 'maplibre-gl'
import { useEffect, useMemo, useRef, useState } from 'react'

import type { Analysis, NearbySettlement } from '@/api/types'
import { distanceText, settlementOrder } from '@/panel/settlements'
import { modelTimeText } from '@/shell/steps'

import { labelPixelRatio } from './labels'
import { compass, labelCandidate } from './nearby'
import { type MapStep, settlementStyle } from './stepView'

/** Las capas de los núcleos, de abajo arriba: los rombos, los rótulos del resto, los de los tres primeros y, encima de
 *  todo y sin apartarse, lo elegido. Un rótulo puede tapar el rombo de otro núcleo, no al revés. Los escudos de las
 *  carreteras (`ROAD_SHIELDS`) van entre los dos rótulos, antes de `labelsFirst`. */
export const NEARBY_LAYERS = {
  labelsRest: 'nearby-labels-rest',
  labelsFirst: 'nearby-labels-first',
  diamonds: 'nearby-diamonds',
  focusDiamond: 'nearby-focus-diamond',
  focusLabel: 'nearby-focus-label',
} as const
const SOURCE = 'nearby-marks'
/** Los escudos de las carreteras (`RoadMarks`): los rombos y los rótulos del resto van debajo. */
export const ROAD_SHIELDS = 'roads-shields'
/** La línea del núcleo elegido a su punto del frente activo, y ese punto. La primera capa de las marcas: lo que va
 *  debajo de ellas se pone antes (`FIRST_MARK_LAYER`). */
const SELECTION_SOURCE = 'nearby-selection'
const SELECTION_LINE = 'nearby-selection-line'
export const FIRST_MARK_LAYER = SELECTION_LINE
const SELECTION_FRONT = 'nearby-selection-front'
/** Los rótulos que van encima de los escudos: los tres primeros de la lista. */
const FIRST_LABELS = 3
/** El color de lo elegido, el del acento. */
const ACCENT = '#2fc4cf'
/** El de lo modelado: los núcleos alcanzados y su hora de llegada (la maqueta del cliente final). */
const REACHED = '#ff7a1a'
const ARRIVAL_TEXT = '#ffb35c'
/** Las fuentes de los rótulos, las de la app: sin glifos de MapLibre, que necesitarían red. */
const NAME_FONT = '600 12px Barlow'
const DETAIL_FONT = '500 11px "IBM Plex Mono"'
/** Por debajo de este ancho, el móvil: menos rótulos. */
const MOBILE = '(max-width: 899px)'


/** Un lienzo de `w` × `h` px a la densidad de la pantalla. */
function canvas(w: number, h: number): [HTMLCanvasElement, CanvasRenderingContext2D] {
  const c = document.createElement('canvas')
  const dpr = labelPixelRatio()
  c.width = Math.ceil(w * dpr)
  c.height = Math.ceil(h * dpr)
  const context = c.getContext('2d')!
  context.scale(dpr, dpr)
  return [c, context]
}

/** El rombo de un núcleo: blanco con borde oscuro; dentro del área quemada, del color de lo quemado; elegido, con el
 *  brillo del acento. */
function diamond(fill: string, stroke: string, focus: boolean): HTMLCanvasElement {
  const size = focus ? 22 : 16
  const [c, x] = canvas(size, size)
  x.translate(size / 2, size / 2)
  x.rotate(Math.PI / 4)
  if (focus) {
    x.shadowColor = ACCENT
    x.shadowBlur = 8
  }
  x.fillStyle = fill
  x.strokeStyle = stroke
  x.lineWidth = focus ? 2.2 : 1.6
  x.fillRect(-4, -4, 8, 8)
  x.shadowBlur = 0
  x.strokeRect(-4, -4, 8, 8)
  return c
}

const measure = (font: string, text: string) => {
  const x = document.createElement('canvas').getContext('2d')!
  x.font = font
  return x.measureText(text).width
}

/** La nube del icono del humo en su lienzo de 20 × 16: tres círculos (cx, cy, r). El mismo dibujo que `SmokeIcon`. */
const CLOUD: readonly (readonly [number, number, number])[] = [
  [6.6, 7.4, 2.6],
  [10.4, 5.6, 3.4],
  [14, 7.8, 2.2],
]

/** «Bajo el humo» (`SmokeIcon`, el `ICONO_HUMO` de la maqueta) en el lienzo, con su esquina en (x0, y0) y `height` px
 *  de alto: una nube y dos líneas de bruma, en el gris del humo. */
function drawSmoke(x: CanvasRenderingContext2D, x0: number, y0: number, height: number) {
  const k = height / 16
  x.save()
  x.translate(x0, y0)
  x.scale(k, k)
  x.fillStyle = 'rgb(220, 220, 220)'
  for (const [cx, cy, r] of CLOUD) {
    x.beginPath()
    x.arc(cx, cy, r, 0, 2 * Math.PI)
    x.fill()
  }
  x.fillRect(6.6, 6.6, 7.4, 3.4)
  x.strokeStyle = 'rgb(220, 220, 220)'
  x.lineWidth = 1.5
  x.lineCap = 'round'
  x.beginPath()
  x.moveTo(3, 12.6)
  x.lineTo(12.4, 12.6)
  x.moveTo(7.2, 15)
  x.lineTo(16.8, 15)
  x.stroke()
  x.restore()
}

/** Un rótulo: el nombre y, detrás, `detail` en `color` (o nada) y, bajo el humo, su icono; elegido, con el borde del
 *  acento. `iconoRotulo()` de la maqueta. */
function tag(name: string, detail: string, focus: boolean, smoke: boolean, color = '#9ca5ae'): HTMLCanvasElement {
  const nameWidth = measure(NAME_FONT, name)
  const detailText = detail ? ` ${detail}` : ''
  const detailWidth = detail ? measure(DETAIL_FONT, detailText) : 0
  const w = Math.ceil(nameWidth + detailWidth + 13 + (smoke ? 22 : 0))
  const h = 19
  const [c, x] = canvas(w + 2, h + 2)
  x.fillStyle = 'rgba(13, 15, 17, 0.86)'
  x.fillRect(1, 1, w, h)
  if (focus) {
    x.strokeStyle = ACCENT
    x.lineWidth = 1.2
    x.strokeRect(1.5, 1.5, w - 1, h - 1)
  }
  x.textBaseline = 'middle'
  x.font = NAME_FONT
  x.fillStyle = '#ffffff'
  x.fillText(name, 7, 1 + h / 2 + 0.5)
  if (detail) {
    x.font = DETAIL_FONT
    x.fillStyle = color
    x.fillText(detailText, 7 + nameWidth, 1 + h / 2 + 0.5)
  }
  if (smoke) drawSmoke(x, 7 + nameWidth + detailWidth + 5, 1 + (h - 11) / 2, 11)
  return c
}

/** Lo que dice el rótulo de un núcleo detrás de su nombre: la distancia y el rumbo desde el frente activo, como en la
 *  lista, o «dentro» si cae en el área quemada. */
const detailOf = ({ in_burned_area, distance, bearing_deg }: NearbySettlement) =>
  in_burned_area ? 'dentro' : `${distanceText(distance.value)} ${compass(bearing_deg)}`

/** Lo que los rótulos saben además del análisis: qué núcleos están bajo el humo de la imagen y, con la
 *  propagación potencial, los minutos hasta que les llega el fuego desde `start` (la hora de la imagen). */
export interface SettlementMarks {
  underSmoke: boolean[]
  arrivals: (number | null)[]
  start: string | null
}

/** Pone en el estilo los iconos de los núcleos: los rombos, y por cada núcleo su rótulo (también elegido), el de solo
 *  el nombre (un día anterior) y, si le llega el fuego modelado, el de su hora de llegada; y da sus puntos. */
function paintSettlements(
  map: MapLibreMap,
  settlements: NearbySettlement[],
  marks: SettlementMarks,
  ranks: number[],
  mobile: boolean,
): GeoJSON.Feature[] {
  addIcon(map, 'nearby-diamond', diamond('#ffffff', 'rgba(0, 0, 0, 0.7)', false))
  addIcon(map, 'nearby-diamond-inside', diamond('rgb(200, 30, 110)', '#ffffff', false))
  addIcon(map, 'nearby-diamond-reached', diamond(REACHED, '#ffffff', false))
  addIcon(map, 'nearby-diamond-focus', diamond('#ffffff', ACCENT, true))
  return settlements.map((s, i) => {
    const smoke = marks.underSmoke[i] ?? false
    // Dentro del área quemada no es alcanzado: ya ardía (el glosario, «Núcleo amenazado»; `threatenedBy` de la lista).
    const arrival = s.in_burned_area ? null : (marks.arrivals[i] ?? null)
    addIcon(map, `nearby-label-${i}`, tag(s.name, detailOf(s), false, smoke))
    addIcon(map, `nearby-label-focus-${i}`, tag(s.name, detailOf(s), true, smoke))
    addIcon(map, `nearby-name-${i}`, tag(s.name, '', false, smoke))
    if (arrival !== null && arrival > 0 && marks.start)
      addIcon(
        map,
        `nearby-arrival-${i}`,
        tag(s.name, `llega ~${modelTimeText(marks.start, arrival)}`, false, smoke, ARRIVAL_TEXT),
      )
    return {
      type: 'Feature',
      geometry: { type: 'Point', coordinates: s.lonlat },
      properties: {
        i,
        rank: ranks[i],
        candidate: labelCandidate(s, ranks[i]!, mobile),
        label: `nearby-label-${i}`,
        focus: `nearby-label-focus-${i}`,
        name: `nearby-name-${i}`,
        arrivalLabel: `nearby-arrival-${i}`,
        arrival: arrival ?? -1,
        diamond: s.in_burned_area ? 'nearby-diamond-inside' : 'nearby-diamond',
      },
    }
  })
}

const NO_MARKS: SettlementMarks = { underSmoke: [], arrivals: [], start: null }

/** Pone una imagen de lienzo en el estilo, si no está. */
function addIcon(map: MapLibreMap, id: string, c: HTMLCanvasElement) {
  if (map.hasImage(id)) map.removeImage(id)
  map.addImage(id, c.getContext('2d')!.getImageData(0, 0, c.width, c.height), { pixelRatio: labelPixelRatio() })
}

/** Las capas que se pulsan, de arriba abajo. */
const PICKABLE = [
  NEARBY_LAYERS.labelsFirst,
  NEARBY_LAYERS.labelsRest,
  NEARBY_LAYERS.diamonds,
]
/** Lo elegido, encima de todo: también se pulsa, y se ve aunque «Núcleos cercanos» esté apagado. */
const FOCUS = [NEARBY_LAYERS.focusLabel, NEARBY_LAYERS.focusDiamond]

/** Qué hay cerca del frente activo en el mapa, como la variante B de la maqueta del cliente final:
 *  capas de símbolos de WebGL con los iconos dibujados en lienzo, en vez de marcadores HTML, que MapLibre recolocaba y
 *  comprobaba contra el relieve en cada fotograma (~9 ms por fotograma al girar en la maqueta). Un rombo por núcleo y,
 *  en los de `labelCandidate`, su rótulo; MapLibre aparta los que chocan por su puesto en la lista (`settlementOrder`).
 *  Lo elegido (`selected`) va encima de todo y sin apartarse, con su línea hasta su punto del frente y la retícula, que
 *  se ve aunque el relieve lo tape. Pulsar una marca lo elige (`onPick`). `map`: el mapa ya cargado, o null. `on`:
 *  «Núcleos cercanos», en «Capas». */
export function useNearbyMarks(
  map: MapLibreMap | null,
  analysis: Analysis,
  on: boolean,
  selected: number | null,
  onPick: (index: number) => void,
  marks: SettlementMarks = NO_MARKS,
  step: MapStep = { kind: 'image' },
): void {
  const settlements = analysis.nearby?.settlements
  const pick = useRef(onPick)
  const latestMarks = useRef(marks)
  useEffect(() => {
    pick.current = onPick
    latestMarks.current = marks
  })
  /** El mapa en el que ya están puestas las capas, para lo que va después (la visibilidad y lo elegido). */
  const [ready, setReady] = useState<MapLibreMap | null>(null)
  /** El puesto de cada núcleo, el de la lista: la prioridad de los rótulos. */
  const ranks = useMemo(() => {
    const out = new Array<number>(settlements?.length ?? 0)
    settlementOrder(settlements ?? []).forEach((i, rank) => (out[i] = rank))
    return out
  }, [settlements])

  useEffect(() => {
    if (!map || !settlements?.length) return
    let open = true
    const mobile = window.matchMedia?.(MOBILE).matches ?? false
    // Las fuentes van en la compilación, pero pueden terminar de cargar después: sin ellas, el lienzo usaría otras.
    void Promise.all([NAME_FONT, DETAIL_FONT].map((font) => document.fonts?.load(font))).finally(() => {
      if (!open || !map.style) return
      const features = paintSettlements(map, settlements, latestMarks.current, ranks, mobile)
      map.addSource(SOURCE, { type: 'geojson', data: { type: 'FeatureCollection', features } })
      map.addSource(SELECTION_SOURCE, { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      const flat = { 'icon-rotation-alignment': 'viewport', 'icon-pitch-alignment': 'viewport' } as const
      const rank: ExpressionSpecification = ['get', 'rank']
      const placed = { ...flat, 'icon-allow-overlap': false, 'icon-padding': 2, 'symbol-sort-key': rank }
      const over = { ...flat, 'icon-allow-overlap': true, 'icon-ignore-placement': true }
      const labelAt = { 'icon-anchor': 'left' as const, 'icon-offset': [8, 0] as [number, number] }
      const none: FilterSpecification = ['==', ['get', 'i'], -1]
      // Los escudos de las carreteras, si ya están, quedan entre los dos rótulos.
      const belowShields = map.getLayer(ROAD_SHIELDS) ? ROAD_SHIELDS : undefined
      map.addLayer(
        {
          id: SELECTION_LINE,
          type: 'line',
          source: SELECTION_SOURCE,
          filter: ['==', ['geometry-type'], 'LineString'],
          paint: { 'line-color': ACCENT, 'line-width': 2.2, 'line-dasharray': [2, 1.4] },
        },
        belowShields,
      )
      map.addLayer(
        {
          id: SELECTION_FRONT,
          type: 'circle',
          source: SELECTION_SOURCE,
          filter: ['==', ['geometry-type'], 'Point'],
          paint: {
            'circle-radius': 7,
            'circle-color': 'rgba(0, 0, 0, 0)',
            'circle-stroke-color': ACCENT,
            'circle-stroke-width': 2.2,
          },
        },
        belowShields,
      )
      map.addLayer(
        {
          id: NEARBY_LAYERS.diamonds,
          type: 'symbol',
          source: SOURCE,
          layout: { ...over, 'icon-image': ['get', 'diamond'] },
        },
        belowShields,
      )
      map.addLayer(
        {
          id: NEARBY_LAYERS.labelsRest,
          type: 'symbol',
          source: SOURCE,
          filter: none,
          layout: { ...placed, ...labelAt, 'icon-image': ['get', 'label'] },
        },
        belowShields,
      )
      map.addLayer({
        id: NEARBY_LAYERS.labelsFirst,
        type: 'symbol',
        source: SOURCE,
        filter: none,
        layout: { ...placed, ...labelAt, 'icon-image': ['get', 'label'] },
      })
      map.addLayer({
        id: NEARBY_LAYERS.focusDiamond,
        type: 'symbol',
        source: SOURCE,
        filter: none,
        layout: { ...over, 'icon-image': 'nearby-diamond-focus' },
      })
      map.addLayer({
        id: NEARBY_LAYERS.focusLabel,
        type: 'symbol',
        source: SOURCE,
        filter: none,
        layout: { ...over, 'icon-image': ['get', 'focus'], 'icon-anchor': 'left', 'icon-offset': [10, 0] },
      })
      setReady(map)
    })
    const choose = (e: MapLayerMouseEvent) => {
      const i = e.features?.[0]?.properties?.i
      if (typeof i === 'number') pick.current(i)
    }
    const pointer = () => (map.getCanvas().style.cursor = 'pointer')
    const plain = () => (map.getCanvas().style.cursor = '')
    for (const id of [...FOCUS, ...PICKABLE]) {
      map.on('click', id, choose)
      map.on('mouseenter', id, pointer)
      map.on('mouseleave', id, plain)
    }
    return () => {
      open = false
      setReady(null)
      for (const id of [...FOCUS, ...PICKABLE]) {
        map.off('click', id, choose)
        map.off('mouseenter', id, pointer)
        map.off('mouseleave', id, plain)
      }
      if (!map.style) return
      for (const id of [...FOCUS, ...PICKABLE, SELECTION_LINE, SELECTION_FRONT]) if (map.getLayer(id)) map.removeLayer(id)
      for (const id of [SOURCE, SELECTION_SOURCE]) if (map.getSource(id)) map.removeSource(id)
    }
  }, [map, settlements, ranks])

  // El humo y la llegada, que llegan después (la propagación): los rótulos se vuelven a pintar con ellos.
  useEffect(() => {
    if (!map || ready !== map || !settlements?.length) return
    const mobile = window.matchMedia?.(MOBILE).matches ?? false
    const features = paintSettlements(map, settlements, marks, ranks, mobile)
    map.getSource<GeoJSONSource>(SOURCE)?.setData({ type: 'FeatureCollection', features })
  }, [map, ready, settlements, ranks, marks])

  // El paso de la línea de tiempo: en lo modelado, los alcanzados hasta su hora, en naranja y con su llegada; en un
  // día anterior, solo el nombre.
  useEffect(() => {
    if (!map || ready !== map) return
    const style = settlementStyle(step, FIRST_LABELS)
    map.setLayoutProperty(NEARBY_LAYERS.diamonds, 'icon-image', style.diamond)
    for (const id of [NEARBY_LAYERS.labelsFirst, NEARBY_LAYERS.labelsRest])
      map.setLayoutProperty(id, 'icon-image', style.label)
    map.setFilter(NEARBY_LAYERS.labelsFirst, style.first)
    map.setFilter(NEARBY_LAYERS.labelsRest, style.rest)
  }, [map, ready, step])

  // Lo que se ve: los rombos y los rótulos, con «Núcleos cercanos»; lo elegido, su línea al frente y su retícula,
  // siempre, como en la maqueta.
  useEffect(() => {
    if (!map || ready !== map || !settlements?.length) return
    let reticle: Marker | null = null
    const apply = () => {
      for (const id of PICKABLE) map.setLayoutProperty(id, 'visibility', on ? 'visible' : 'none')
      for (const id of [NEARBY_LAYERS.focusDiamond, NEARBY_LAYERS.focusLabel])
        map.setFilter(id, ['==', ['get', 'i'], selected ?? -1])
      const chosen = selected !== null ? settlements[selected] : undefined
      const features: GeoJSON.Feature[] =
        chosen && !chosen.in_burned_area
          ? [
              {
                type: 'Feature',
                properties: {},
                geometry: { type: 'LineString', coordinates: [chosen.front_lonlat, chosen.lonlat] },
              },
              { type: 'Feature', properties: {}, geometry: { type: 'Point', coordinates: chosen.front_lonlat } },
            ]
          : []
      map.getSource<GeoJSONSource>(SELECTION_SOURCE)?.setData({ type: 'FeatureCollection', features })
      reticle?.remove()
      reticle = null
      if (chosen) {
        const element = document.createElement('div')
        element.className = 'map-reticle'
        element.innerHTML = '<i></i><i></i><i></i><i></i>'
        reticle = new Marker({ element, opacityWhenCovered: '1' }).setLngLat(chosen.lonlat).addTo(map)
      }
    }
    apply()
    return () => {
      reticle?.remove()
    }
  }, [map, ready, settlements, on, selected])
}
