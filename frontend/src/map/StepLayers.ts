import type { ImageSource, Map as MapLibreMap } from 'maplibre-gl'
import { useEffect } from 'react'

import type { Corners, PrecomputedLayers, Propagation, Timeline } from '@/capas'
import { modelTimeText } from '@/shell/steps'

import { labelPixelRatio, lineLabel } from './labels'
import type { LayerToggles } from './mapControls'
import { FIRST_MARK_LAYER } from './NearbyMarks'
import { type MapStep, stepFilters, stepLayers } from './stepView'

/** Las capas de un día anterior (`t-*` de la maqueta del cliente final): su True Color (con una imagen de fondo), su
 *  área quemada, su humo y su fuego activo en imágenes, y el borde de lo quemado y el frente activo en líneas. */
export const DAY_LAYERS = {
  background: 'day-background',
  burned: 'day-burned',
  smoke: 'day-smoke',
  border: 'day-border',
  fire: 'day-fire',
  frontHalo: 'day-front-halo',
  front: 'day-front',
} as const
const DAY_LINES = 'day-lines'
/** Las de lo modelado (`p-*`): las bandas de llegada en una imagen y las isocronas, con la hora de la del paso. */
export const MODEL_LAYERS = {
  bands: 'propagation-bands',
  isochrones: 'propagation-isochrones',
  labels: 'propagation-labels',
} as const

/** Dónde van, en la pila de capas de MapView: el fondo del día, debajo de los rellenos del análisis (`fills`); las
 *  imágenes, debajo de la cuadrícula (`grid`); el borde, debajo del grupo de deck.gl (`deck`). Las líneas de arriba, el
 *  fuego del día y las isocronas, debajo de las marcas. */
export interface StepAnchors {
  fills: string
  grid: string
  deck: string | undefined
}

const RED = '#ef1d1d'
const BURNED = 'rgb(225, 45, 130)'

const below = (map: MapLibreMap, id: string | undefined) => (id && map.getLayer(id) ? id : undefined)

function addImageLayer(map: MapLibreMap, id: string, url: string, coordinates: Corners, before: string | undefined) {
  map.addSource(id, { type: 'image', url, coordinates })
  map.addLayer(
    { id, type: 'raster', source: id, layout: { visibility: 'none' }, paint: { 'raster-fade-duration': 0 } },
    below(map, before),
  )
}

function addDayLayers(map: MapLibreMap, timeline: Timeline, anchors: StepAnchors) {
  const first = timeline.days[0]!
  const corners = timeline.corners_lonlat
  const hidden = { visibility: 'none' } as const
  const line = { 'line-join': 'round', 'line-cap': 'round' } as const
  addImageLayer(map, DAY_LAYERS.background, first.images.true_color, corners, anchors.fills)
  addImageLayer(map, DAY_LAYERS.burned, first.images.burned_area, corners, anchors.grid)
  addImageLayer(map, DAY_LAYERS.smoke, first.images.smoke, corners, anchors.grid)
  map.addSource(DAY_LINES, { type: 'geojson', data: timeline.lines as GeoJSON.FeatureCollection })
  map.addLayer(
    {
      id: DAY_LAYERS.border,
      type: 'line',
      source: DAY_LINES,
      layout: { ...hidden, 'line-join': 'round' },
      paint: { 'line-color': BURNED, 'line-width': 2 },
    },
    below(map, anchors.deck),
  )
  addImageLayer(map, DAY_LAYERS.fire, first.images.active_fire, corners, FIRST_MARK_LAYER)
  map.addLayer(
    {
      id: DAY_LAYERS.frontHalo,
      type: 'line',
      source: DAY_LINES,
      layout: { ...hidden, ...line },
      paint: { 'line-color': 'rgba(0, 0, 0, 0.6)', 'line-width': 6 },
    },
    below(map, FIRST_MARK_LAYER),
  )
  map.addLayer(
    {
      id: DAY_LAYERS.front,
      type: 'line',
      source: DAY_LINES,
      layout: { ...hidden, ...line },
      paint: { 'line-color': RED, 'line-width': 3 },
    },
    below(map, FIRST_MARK_LAYER),
  )
}

function addModelLayers(map: MapLibreMap, propagation: Propagation, anchors: StepAnchors) {
  const { bands, isochrones, hours, start_utc } = propagation
  const last = String(hours.at(-1) ?? 24)
  addImageLayer(map, MODEL_LAYERS.bands, bands.images[last] ?? '', bands.corners_lonlat, anchors.grid)
  map.addSource(MODEL_LAYERS.isochrones, { type: 'geojson', data: isochrones as GeoJSON.FeatureCollection })
  map.addLayer(
    {
      id: MODEL_LAYERS.isochrones,
      type: 'line',
      source: MODEL_LAYERS.isochrones,
      layout: { visibility: 'none', 'line-join': 'round' },
      paint: { 'line-color': '#f5f1e6', 'line-width': 1.5, 'line-dasharray': [3, 2] },
    },
    below(map, FIRST_MARK_LAYER),
  )
  for (const h of hours)
    map.addImage(`isochrone-${h}`, lineLabel(`+${h} h · ${modelTimeText(start_utc, h * 60)}`), {
      pixelRatio: labelPixelRatio(),
    })
  map.addLayer(
    {
      id: MODEL_LAYERS.labels,
      type: 'symbol',
      source: MODEL_LAYERS.isochrones,
      layout: {
        visibility: 'none',
        'symbol-placement': 'line',
        'symbol-spacing': 1400,
        'icon-image': ['concat', 'isochrone-', ['to-string', ['get', 'hours']]],
        'icon-rotation-alignment': 'viewport',
        'icon-pitch-alignment': 'viewport',
        'icon-padding': 4,
      },
    },
    below(map, FIRST_MARK_LAYER),
  )
}

/** Cambia la imagen de una fuente si no es ya esa. */
function setImage(map: MapLibreMap, id: string, url: string, coordinates: Corners) {
  const source = map.getSource<ImageSource>(id)
  if (source && source.url !== url) source.updateImage({ url, coordinates })
}

/** Las capas propias del paso de la línea de tiempo (`ponPaso()` de la maqueta), que se ponen la primera vez
 *  que hacen falta: en un día anterior, las de su día (`stepLayers`), con su True Color si el fondo es una imagen
 *  (`dayBackground`); en lo modelado, las bandas de llegada hasta su hora y las isocronas, con la suya rotulada.
 *  `shown`: lo encendido en «Capas», con la opacidad de los rellenos y la intensidad del humo (`fill`). */
export function useStepLayers(
  map: MapLibreMap | null,
  layers: PrecomputedLayers | null,
  step: MapStep,
  shown: LayerToggles,
  fill: { opacity: number; smoke: number },
  dayBackground: boolean,
  anchors: StepAnchors,
): void {
  const timeline = layers?.timeline ?? null
  const propagation = layers?.propagation ?? null
  useEffect(() => {
    if (!map) return
    const show = (id: string, on: boolean) =>
      map.getLayer(id) && map.setLayoutProperty(id, 'visibility', on ? 'visible' : 'none')
    const visible = stepLayers(step, shown)
    const filters = stepFilters(step)
    if (timeline?.days.length) {
      const day = step.kind === 'day' ? timeline.days.find((d) => d.date === step.day) : undefined
      if (day && !map.getSource(DAY_LAYERS.background)) addDayLayers(map, timeline, anchors)
      if (day) {
        const corners = timeline.corners_lonlat
        setImage(map, DAY_LAYERS.background, day.images.true_color, corners)
        setImage(map, DAY_LAYERS.burned, day.images.burned_area, corners)
        setImage(map, DAY_LAYERS.smoke, day.images.smoke, corners)
        setImage(map, DAY_LAYERS.fire, day.images.active_fire, corners)
      }
      if (map.getSource(DAY_LAYERS.background)) {
        map.setFilter(DAY_LAYERS.border, filters.dayBorder)
        for (const id of [DAY_LAYERS.front, DAY_LAYERS.frontHalo]) map.setFilter(id, filters.dayFront)
        show(DAY_LAYERS.background, Boolean(day) && dayBackground)
        show(DAY_LAYERS.burned, Boolean(day) && visible.dayBurned)
        show(DAY_LAYERS.smoke, Boolean(day) && visible.daySmoke)
        show(DAY_LAYERS.border, Boolean(day) && visible.dayBorder)
        for (const id of [DAY_LAYERS.fire, DAY_LAYERS.frontHalo, DAY_LAYERS.front])
          show(id, Boolean(day) && visible.dayFire)
        map.setPaintProperty(DAY_LAYERS.burned, 'raster-opacity', fill.opacity)
        map.setPaintProperty(DAY_LAYERS.smoke, 'raster-opacity', fill.smoke)
      }
    }
    if (propagation) {
      const hours = step.kind === 'model' ? step.hours : undefined
      const image = hours !== undefined ? propagation.bands.images[String(hours)] : undefined
      if (image && !map.getSource(MODEL_LAYERS.bands)) addModelLayers(map, propagation, anchors)
      if (map.getSource(MODEL_LAYERS.bands)) {
        if (image) setImage(map, MODEL_LAYERS.bands, image, propagation.bands.corners_lonlat)
        map.setFilter(MODEL_LAYERS.isochrones, filters.isochrones)
        map.setFilter(MODEL_LAYERS.labels, filters.isochroneLabels)
        map.setPaintProperty(MODEL_LAYERS.isochrones, 'line-width', filters.isochroneWidth)
        for (const id of Object.values(MODEL_LAYERS)) show(id, Boolean(image) && visible.propagation)
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- las anclas son constantes de MapView
  }, [map, timeline, propagation, step, shown, fill.opacity, fill.smoke, dayBackground])
}
