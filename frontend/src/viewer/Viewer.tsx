// Los controles son los del mapa, con sus estilos.
import '@/map/map.css'
import './viewer.css'

import { OrthographicView, type PickingInfo, type ViewStateChangeParameters } from '@deck.gl/core'
import { ClipExtension, type ClipExtensionProps } from '@deck.gl/extensions'
import { BitmapLayer } from '@deck.gl/layers'
import DeckGL, { type DeckGLRef } from '@deck.gl/react'
import { type KeyboardEvent, useEffect, useMemo, useRef, useState } from 'react'

import { resolveAsset } from '@/api/client'
import type { Analysis } from '@/api/types'
import { BACKGROUNDS } from '@/map/backgrounds'
import { BasemapPicker } from '@/map/BasemapPicker'
import { loadBurnedAreaImage } from '@/map/burnedAreaImage'
import { LayersMenu } from '@/map/LayersMenu'
import { Legend } from '@/map/Legend'
import { availableLayers, type LayerToggle, type LayerToggles, MAP_INITIAL, useLayerToggles } from '@/map/mapControls'
import { fireAndSmokeLayers } from '@/map/mapLayers'
import { passes, Sliders, useThreshold } from '@/map/Sliders'

import { type BurnedAreaFill, burnedAreaLayers } from './border'
import { contextLayers } from './context'
import { burnedZonesAt, levelGroups } from './layers'
import { smokeDirectionLayers } from './smokeDirection'
import { useSize } from './useSize'
import { useZoneHover } from './useZoneHover'
import { useChromeMargin } from './useChromeMargin'
import { fitView, type ImageViewState } from './view'
import { ZoneTooltip } from './ZoneTooltip'

interface ViewerProps {
  analysis: Analysis
  url: string
}

/** Las imágenes del reto que enseña el visor, en el orden de sus selectores. */
const IMAGES = ['true_color', 'swir'] as const
type ViewerImage = (typeof IMAGES)[number]
const other = (image: ViewerImage): ViewerImage => (image === 'true_color' ? 'swir' : 'true_color')

/** Las dos imágenes de la cortina de «Comparar», y lo que había encendido en «Capas» al empezar. */
interface Comparison {
  left: ViewerImage
  right: ViewerImage
  before: LayerToggles
}

const VIEW = new OrthographicView({ id: 'image', flipY: true })
const CLIP = new ClipExtension()
/** Más allá de cualquier imagen, en px: el recorte de un lado que no tiene cortina. */
const FAR = 1e9
/** Lo más cerca: 16 px de pantalla por píxel de la imagen, donde ya se ven los píxeles. */
const MAX_ZOOM = 4
/** Lo que mueve la cortina cada flecha del teclado. */
const SPLIT_STEP = 0.05
/** Como en la maqueta, la cortina no sale del 5 % al 95 % de la vista: su asa no se sale. */
const clampSplit = (split: number) => Math.min(0.95, Math.max(0.05, split))

/** El relleno del área quemada del análisis, pintado en un worker con cada análisis (`loadBurnedAreaImage`), y dónde va
 *  en píxeles de la imagen; null mientras se pinta el primero y sin área quemada. Con `saved`, el de las zonas que se
 *  salvaron, como en el mapa; con `onlyHigh`, solo lo probable. */
function useBurnedAreaFill(analysis: Analysis, saved = false, onlyHigh = false): BurnedAreaFill | null {
  const [fill, setFill] = useState<BurnedAreaFill | null>(null)
  useEffect(() => {
    const cancel = new AbortController()
    loadBurnedAreaImage(analysis, cancel.signal, { space: 'pixel', saved, onlyHigh }).then(
      (painted) => {
        if (cancel.signal.aborted) return
        if (!painted) return setFill(null)
        const { data, width, height, coordinates } = painted
        const [[left, top], , [right, bottom]] = coordinates
        const image = new ImageData(data as Uint8ClampedArray<ArrayBuffer>, width, height)
        setFill({ image, bounds: [left, bottom, right, top] })
      },
      () => {}, // el visor se ha cerrado
    )
    return () => cancel.abort()
  }, [analysis, saved, onlyHigh])
  // Mientras se pinta el de un análisis nuevo (llega un extra), se ve el de antes: el relleno no parpadea.
  return fill
}

/** El Visor, con el diseño del mapa: la imagen del reto a todo su hueco y, encima, las capas como las
 *  dibuja el mapa, en los píxeles de la imagen, con lo que enciende al abrir y los textos de Capas y de la leyenda del
 *  mapa de B. Encima de la imagen, sus controles: «Capas ▾» y «Comparar» arriba a la izquierda; la leyenda
 *  abajo a la izquierda; y «Fondo» (la True Color o la SWIR), ⌂ y el zoom abajo a la derecha.
 *  «Comparar» pone la cortina de la maqueta: un selector encima de cada lado, con la imagen de «Fondo» a la izquierda y
 *  la otra a la derecha (True Color | SWIR al abrir), y el asa ◀▶; al entrar se apagan las capas y al salir vuelven las
 *  que había. Es lo que se ve cuando la imagen no se sitúa en
 *  el mapa (ADR 0004). */
export function Viewer({ analysis, url }: ViewerProps) {
  const { ref, width, height } = useSize<HTMLDivElement>()
  const toggles = useLayerToggles(MAP_INITIAL)
  const { shown, toggle, opacity, smokeStrength } = toggles
  const { threshold: chosenThreshold, setThreshold } = useThreshold()
  // El umbral de confianza solo vale con «Niveles de confianza» encendido: apagado, se ve todo. Como en el mapa.
  const threshold = shown.levels ? chosenThreshold : 'low'
  const hideLow = threshold !== 'low'
  const available = useMemo(() => availableLayers(analysis, false, 'pixel'), [analysis])
  const on = (layer: LayerToggle) => shown[layer] && available.has(layer)
  const fill = useBurnedAreaFill(analysis, false, threshold === 'high')
  const savedFill = useBurnedAreaFill(analysis, true)
  /** La línea del nivel probable se pide la primera vez que se enseña. */
  const [levelsWanted, setLevelsWanted] = useState(false)
  if (on('burned') && on('levels') && !levelsWanted) setLevelsWanted(true)
  /** La imagen del reto que se ve debajo de las capas: la de «Fondo». */
  const [background, setBackground] = useState<ViewerImage>('true_color')
  const [comparison, setComparison] = useState<Comparison | null>(null)
  const [split, setSplit] = useState(0.5)
  const [viewState, setViewState] = useState<ImageViewState | null>(null)
  const dragging = useRef(false)
  const deck = useRef<DeckGLRef>(null)

  const { grid } = analysis
  // Una imagen diminuta se encaja en el zoom máximo: deck.gl no pasa de él, y los bordes son los de esta vista.
  // Encajada en lo que deja libre la interfaz de encima: la imagen se ve entera sin moverla.
  const margin = useChromeMargin()
  const fitted = useMemo(
    () => (width <= 0 ? null : fitView(grid, width, height, margin, MAX_ZOOM)),
    [grid, width, height, margin],
  )
  const view = viewState ?? fitted
  const enabled = useMemo(
    () =>
      new Set(
        analysis.layers
          .filter((l) => (l.kind === 'active_fire' && shown.fire) || (l.kind === 'smoke' && shown.smoke))
          .map((l) => l.id),
      ),
    [analysis, shown.fire, shown.smoke],
  )
  const groups = useMemo(
    () =>
      levelGroups(analysis, enabled, hideLow).map((g) =>
        g.level && !passes(g.level, threshold) ? { ...g, visible: false } : g,
      ),
    [analysis, enabled, hideLow, threshold],
  )
  const direction = on('smoke') ? (analysis.smoke_direction ?? null) : null
  const [left, right] = comparison ? [comparison.left, comparison.right] : [background, background]
  const [burned, levels] = [on('burned'), on('levels')]

  /** Las zonas del área quemada bajo el punto (x, y) de la vista, como las daría el picking de deck.gl: el visor la
   *  pinta en una imagen, sin polígonos que tocar. */
  function burnedPicks(x: number, y: number): PickingInfo[] {
    if (!view || !burned) return []
    const scale = 2 ** view.zoom
    const [cx, cy] = view.target
    const point: [number, number] = [cx + (x - width / 2) / scale, cy + (y - height / 2) / scale]
    return burnedZonesAt(analysis, point, hideLow).map(
      (zone) => ({ object: zone, sourceLayer: { id: 'burned-area' } }) as unknown as PickingInfo,
    )
  }
  // El tooltip: lo que toca deck.gl (el fuego y el humo) y, debajo, el área quemada.
  const zones = useZoneHover((x, y) => [...(deck.current?.pickMultipleObjects({ x, y }) ?? []), ...burnedPicks(x, y)])
  /** Lo que ve el puntero, también si deck.gl no toca nada pero hay área quemada debajo. */
  const pointed = (info: PickingInfo) => ({ ...info, picked: info.picked || burnedPicks(info.x, info.y).length > 0 })

  // Los bordes son los de la vista encajada: no se aleja más que eso ni se saca la imagen del visor.
  const controller = useMemo(() => {
    if (!fitted) return null
    const [x, y] = fitted.target
    const halfWidth = width / 2 / 2 ** fitted.zoom
    const halfHeight = height / 2 / 2 ** fitted.zoom
    const maxBounds: [[number, number], [number, number]] = [
      [x - halfWidth, y - halfHeight],
      [x + halfWidth, y + halfHeight],
    ]
    return { dragPan: true, scrollZoom: true, doubleClickZoom: true, maxBounds }
  }, [fitted, width, height])

  /** Las capas de deck.gl, de abajo arriba: las imágenes del reto, las capas de contexto (el agua y la ciudad),
   *  las zonas que se salvaron, el área quemada, el humo, el fuego activo y las flechas de las plumas. Cada imagen va a su lado de la cortina, que se mueve en la pantalla: su recorte va en
   *  coordenadas de la imagen. Sin cortina, o con la misma a los dos lados, entera. */
  const layers = useMemo(() => {
    if (!view) return []
    const bounds: [number, number, number, number] = [0, grid.height, grid.width, 0]
    const splitX = view.target[0] + (split * width - width / 2) / 2 ** view.zoom
    return [
      ...IMAGES.map((id) => {
        const [from, to] = left === right ? [-FAR, FAR] : id === left ? [-FAR, splitX] : [splitX, FAR]
        return new BitmapLayer<ClipExtensionProps>({
          id: `image-${id}`,
          image: resolveAsset(url, analysis.images[id].path),
          bounds,
          visible: id === left || id === right,
          extensions: [CLIP],
          clipBounds: [from, -FAR, to, FAR],
        })
      }),
      ...contextLayers(analysis, 'pixel', { water: on('water'), urban: on('urban') }),
      ...(savedFill
        ? [
            new BitmapLayer({
              id: 'saved-zones-fill',
              image: savedFill.image,
              bounds: savedFill.bounds,
              opacity,
              visible: on('saved'),
            }),
          ]
        : []),
      ...burnedAreaLayers(analysis, fill, {
        firePerimeter: on('firePerimeter'),
        burned,
        levels,
        hideLow,
        opacity,
        levelsWanted,
      }),
      ...fireAndSmokeLayers(groups, { levels, opacity, smokeStrength }),
      ...smokeDirectionLayers(direction, view.zoom),
    ]
    // `on` lee `shown` y `available`, que van en la lista.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    view,
    grid,
    split,
    width,
    left,
    right,
    url,
    analysis,
    fill,
    savedFill,
    burned,
    levels,
    hideLow,
    opacity,
    smokeStrength,
    shown,
    available,
    levelsWanted,
    groups,
    direction,
  ])

  /** «Comparar»: al entrar, la imagen de debajo a la izquierda y la otra a la derecha, con las capas apagadas; al
   *  salir, vuelven las capas que había. «Ocultar el nivel bajo» no es una capa: se queda como esté. */
  function toggleComparison() {
    const compared = (Object.keys(shown) as LayerToggle[]).filter((layer) => layer !== 'hideLow')
    if (comparison) {
      for (const layer of compared) toggle(layer, comparison.before[layer])
      setComparison(null)
    } else {
      for (const layer of compared) toggle(layer, false)
      setComparison({ left: background, right: other(background), before: shown })
    }
  }

  function chooseSide(side: 'left' | 'right', value: string) {
    const image = IMAGES.find((id) => id === value)
    if (comparison && image) setComparison({ ...comparison, [side]: image })
  }

  /** + y −: un nivel más cerca o más lejos, con el mismo centro, sin pasar de `MAX_ZOOM` ni alejarse más que la imagen
   *  entera; si así la vista se saliera de la imagen encajada, el centro se aparta del borde, como al moverla. */
  function zoomBy(delta: number) {
    if (!view || !fitted || !controller) return
    const zoom = Math.min(MAX_ZOOM, view.zoom + delta)
    zones.hide() // la imagen se mueve debajo del puntero
    if (zoom <= fitted.zoom) return setViewState(null)
    const [[x0, y0], [x1, y1]] = controller.maxBounds
    const halfWidth = width / 2 / 2 ** zoom
    const halfHeight = height / 2 / 2 ** zoom
    const within = (value: number, low: number, high: number) => Math.min(high, Math.max(low, value))
    const [x, y] = view.target
    setViewState({
      target: [within(x, x0 + halfWidth, x1 - halfWidth), within(y, y0 + halfHeight, y1 - halfHeight), 0],
      zoom,
    })
  }

  /** ⌂: la imagen entera, encajada. */
  function fitImage() {
    zones.hide()
    setViewState(null)
  }

  function moveSplit(clientX: number) {
    const box = ref.current?.getBoundingClientRect()
    if (box) setSplit(clampSplit((clientX - box.left) / box.width))
  }

  /** Guarda la vista que mueve la persona. Al montar y al cambiar de tamaño, deck.gl también la ajusta a `maxBounds` y
   *  avisa sin que nadie la toque: eso no se guarda, o la vista dejaría de encajarse al cambiar el tamaño. */
  function onViewStateChange({ viewState: next, interactionState }: ViewStateChangeParameters) {
    const { inTransition, isDragging, isPanning, isZooming } = interactionState
    if (!(inTransition || isDragging || isPanning || isZooming)) return
    setViewState(next as ImageViewState)
    zones.hide() // la imagen se ha movido debajo del puntero
  }

  function onSplitKey(e: KeyboardEvent) {
    const next: Record<string, number> = {
      ArrowLeft: split - SPLIT_STEP,
      ArrowDown: split - SPLIT_STEP,
      ArrowRight: split + SPLIT_STEP,
      ArrowUp: split + SPLIT_STEP,
      Home: 0,
      End: 1,
    }
    const value = next[e.key]
    if (value === undefined) return
    e.preventDefault()
    setSplit(clampSplit(value))
  }

  const leftPercent = Math.round(split * 100)

  return (
    <div ref={ref} className="viewer">
      {view && controller && (
        <DeckGL
          ref={deck}
          views={VIEW}
          viewState={{ ...view, maxZoom: MAX_ZOOM }}
          onViewStateChange={onViewStateChange}
          controller={controller}
          layers={layers}
          onHover={(info) => zones.onHover(pointed(info))}
          onClick={(info) => zones.onClick(pointed(info))}
        />
      )}
      <div className="map-bar">
        <LayersMenu available={available} {...toggles} />
        <button type="button" className="map-ctrl" aria-pressed={comparison !== null} onClick={toggleComparison}>
          Comparar
        </button>
        <Sliders
          {...toggles}
          threshold={chosenThreshold}
          setThreshold={setThreshold}
          levels={shown.levels && available.has('levels')}
        />
      </div>
      {comparison && (
        <>
          <div className="viewer-side viewer-side-left">
            <select
              aria-label="Imagen a la izquierda de la cortina"
              value={comparison.left}
              onChange={(e) => chooseSide('left', e.target.value)}
            >
              {IMAGES.map((id) => (
                <option key={id} value={id}>
                  ◀ {BACKGROUNDS[id].long}
                </option>
              ))}
            </select>
          </div>
          <div className="viewer-side viewer-side-right">
            <select
              aria-label="Imagen a la derecha de la cortina"
              value={comparison.right}
              onChange={(e) => chooseSide('right', e.target.value)}
            >
              {IMAGES.map((id) => (
                <option key={id} value={id}>
                  {BACKGROUNDS[id].long} ▶
                </option>
              ))}
            </select>
          </div>
          <div className="viewer-curtain" style={{ left: `${split * 100}%` }}>
            <div
              className="viewer-curtain-handle"
              role="slider"
              tabIndex={0}
              aria-label="Cortina entre las dos imágenes"
              aria-valuemin={5}
              aria-valuemax={95}
              aria-valuenow={leftPercent}
              aria-valuetext={
                `${leftPercent} % ${BACKGROUNDS[left].name}, ` + `${100 - leftPercent} % ${BACKGROUNDS[right].name}`
              }
              onPointerDown={(e) => {
                dragging.current = true
                e.currentTarget.setPointerCapture(e.pointerId)
                e.stopPropagation()
              }}
              onPointerMove={(e) => dragging.current && moveSplit(e.clientX)}
              onPointerUp={() => (dragging.current = false)}
              // Un gesto cancelado (el sistema, otra ventana) también suelta la cortina.
              onPointerCancel={() => (dragging.current = false)}
              onLostPointerCapture={() => (dragging.current = false)}
              onKeyDown={onSplitKey}
            >
              ◀▶
            </div>
          </div>
        </>
      )}
      <Legend
        analysis={analysis}
        available={available}
        shown={shown}
        background={comparison ? [comparison.left, comparison.right] : null}
        opacity={opacity}
        smokeStrength={smokeStrength}
        threshold={threshold}
      />
      {!comparison && (
        <div className="map-basemap">
          <BasemapPicker
            options={IMAGES.map((id) => ({ id, thumbnail: resolveAsset(url, analysis.images[id].path) }))}
            chosen={background}
            onChoose={(chosen) => setBackground(IMAGES.find((id) => id === chosen) ?? background)}
          />
        </div>
      )}
      <div className="viewer-nav">
        <div>
          <button
            type="button"
            title="Ver la imagen entera"
            aria-label="Ver la imagen entera"
            onClick={fitImage}
          >
            <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true">
              <path
                d="M3 9.5 10 3l7 6.5M5.5 7.5V17h3.5v-4.5h2V17h3.5V7.5"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinejoin="round"
              />
            </svg>
          </button>
        </div>
        <div>
          <button type="button" title="Acercar" aria-label="Acercar" onClick={() => zoomBy(1)}>
            +
          </button>
          <button type="button" title="Alejar" aria-label="Alejar" onClick={() => zoomBy(-1)}>
            −
          </button>
        </div>
      </div>
      {zones.hover && <ZoneTooltip hover={zones.hover} width={width} height={height} />}
    </div>
  )
}
