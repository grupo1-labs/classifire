import {
  type JumpToOptions,
  Map as MapLibreMap,
  type SkySpecification,
  type SourceSpecification,
  type StyleSpecification,
  type TerrainSpecification,
} from 'maplibre-gl'

import { CAMERA_OPTIONS, indexTerrainTiles, TERRAIN_SOURCE, TILE_LOD } from '../terrain'

// El segundo mapa de Comparar, como `ponComparar()` y `sigueB()` de la maqueta del cliente final: un MapLibre no
// interactivo encima del lienzo del principal, con su misma cámara, su relieve y su cielo, del que solo se ve lo que
// queda a la derecha de la cortina. El fondo de la izquierda es el del principal: lo pone quien monta Comparar.

/** Lo que el segundo mapa toma del principal para verse igual: la fuente del relieve, el relieve puesto (en 3D) y el
 *  cielo. */
export interface MainWorld {
  dem: { id: string; source: SourceSpecification } | null
  terrain: TerrainSpecification | null
  sky: SkySpecification | undefined
}

/** El estilo del segundo mapa: el del fondo de su lado (`style`, de `styleFor`) con el relieve y el cielo del principal.
 *  La fuente del relieve va también en 2D: sin capas que la usen no pide teselas, y así está lista al inclinar. */
export function secondStyle(style: StyleSpecification, { dem, terrain, sky }: MainWorld): StyleSpecification {
  return {
    ...style,
    sources: dem ? { ...style.sources, [dem.id]: dem.source } : style.sources,
    ...(terrain ? { terrain } : {}),
    ...(sky ? { sky } : {}),
  }
}

/** El relieve y el cielo del principal, ahora. */
function mainWorld(main: MapLibreMap): MainWorld {
  const terrain = main.getTerrain()
  const id = terrain?.source ?? TERRAIN_SOURCE
  const source = main.getSource(id)?.serialize() as SourceSpecification | undefined
  return { dem: source ? { id, source } : null, terrain: source ? terrain : null, sky: main.getSky() }
}

/** La cámara del principal: con la altura del centro (en 3D va a la del relieve) y el padding de la interfaz,
 *  que mueven la imagen. Sin ellos, las dos mitades no casan. */
const cameraOf = (main: MapLibreMap): JumpToOptions => ({
  center: main.getCenter(),
  elevation: main.getCenterElevation(),
  zoom: main.getZoom(),
  bearing: main.getBearing(),
  pitch: main.getPitch(),
  padding: main.getPadding(),
})

export interface SecondMap {
  /** El fondo de la derecha: su estilo, de `styleFor`. */
  setStyle: (style: StyleSpecification) => void
  /** El recorte de su contenedor (`curtainCut`): solo se ve a la derecha de la cortina. */
  setClip: (clipPath: string) => void
  /** Lo quita entero: el mapa, su contenedor y lo que escuchaba del principal. */
  remove: () => void
}

/** Abre el segundo mapa encima del lienzo de `main`, ya cargado, con el estilo `style`. Va dentro del contenedor del
 *  lienzo del principal, justo después de él: queda debajo de sus marcadores y de sus controles, y sin eventos, que
 *  siguen yendo al principal. Ocupa lo mismo que el principal y cambia de tamaño con él. Sigue su cámara en cada `move` y
 *  su relieve, puesto o quitado, y se pinta con él (`paintAfter`). */
export function createSecondMap(main: MapLibreMap, style: StyleSpecification): SecondMap {
  const container = document.createElement('div')
  container.className = 'compare-second-map'
  // En línea: MapLibre pone `position: relative` a su contenedor con `.maplibregl-map`.
  Object.assign(container.style, { position: 'absolute', inset: '0', pointerEvents: 'none' })
  main.getCanvasContainer().insertBefore(container, main.getCanvas().nextSibling)

  let base = style
  let applied = secondStyle(base, mainWorld(main))
  const second = new MapLibreMap({
    container,
    style: applied,
    interactive: false,
    attributionControl: false,
    trackResize: false,
    ...CAMERA_OPTIONS,
  })
  const stopPainting = paintAfter(main, second)

  /** El estilo con el fondo de la derecha y el relieve del principal, solo si cambia: `Compare` lo vuelve a pedir al
   *  abrir, y un estilo nuevo mientras carga el anterior lo carga entero otra vez. */
  const restyle = () => {
    const next = secondStyle(base, mainWorld(main))
    if (JSON.stringify(next) === JSON.stringify(applied)) return
    applied = next
    second.setStyle(next)
  }
  const follow = () => second.jumpTo(cameraOf(main))
  const resize = () => {
    second.resize()
    follow()
  }
  // Con cada estilo, también al cambiarlo (MapLibre acaba los cambios con `style.load`), el detalle de las teselas de la
  // app; y con cada relieve, su índice.
  second.on('style.load', () => second.setSourceTileLodParams(...TILE_LOD))
  second.on('terrain', () => {
    if (second.terrain) indexTerrainTiles(second)
  })
  main.on('move', follow)
  main.on('resize', resize)
  main.on('terrain', restyle)
  follow()

  return {
    setStyle: (next) => {
      base = next
      restyle()
    },
    setClip: (clipPath) => {
      container.style.clipPath = clipPath
    },
    remove: () => {
      main.off('move', follow)
      main.off('resize', resize)
      main.off('terrain', restyle)
      stopPainting()
      second.remove()
      container.remove()
    },
  }
}

/** Pinta `second` justo después de `main`, en su mismo fotograma y una sola vez, con la exageración del relieve con la
 *  que se acaba de pintar `main` (en 3D cambia con la inclinación). Los fotogramas que pide `second` (al moverse, al
 *  llegar sus teselas, en sus fundidos) se los pide a `main`: MapLibre 6.14 solo los pide en `triggerRepaint`. Con su
 *  propio `requestAnimationFrame`, como en la maqueta, iba un fotograma por detrás con la cámara de MapLibre (arrastrar,
 *  la rueda) y la cortina descasaba las dos mitades al moverse; pintándolo además tras `main`, se pintaba dos veces.
 *  Devuelve la función que lo deja de hacer. */
function paintAfter(main: MapLibreMap, second: MapLibreMap): () => void {
  let requested = false
  second.triggerRepaint = () => {
    requested = true
    main.triggerRepaint()
  }
  const paint = () => {
    if (main.terrain && second.terrain && second.terrain.exaggeration !== main.terrain.exaggeration) {
      second.terrain.exaggeration = main.terrain.exaggeration
      requested = true
    }
    if (!requested) return
    requested = false
    second.redraw()
  }
  main.on('render', paint)
  return () => main.off('render', paint)
}
