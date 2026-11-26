import "maplibre-gl/dist/maplibre-gl.css";
import "./map.css";

import type { PickingInfo } from "@deck.gl/core";
import { MapboxOverlay } from "@deck.gl/mapbox";
import {
  type GeoJSONSource,
  type ImageSource,
  type LayerSpecification,
  LngLat,
  Map as MapLibreMap,
  type MapLibreEvent,
  type MapMouseEvent,
  ScaleControl,
  setWorkerUrl,
  type SourceSpecification,
  type StyleSpecification,
} from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import {
  type MouseEvent as ReactMouseEvent,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { resolveAsset } from "@/api/client";
import type { Analysis, Contours } from "@/api/types";
import type { Corners, WindGrid } from "@/capas";
import { underSmoke } from "@/data/underSmoke";
import { type GalleryEntry, loadGallery } from "@/gallery";
import { arrivals } from "@/panel/settlements";
import { setCursorWindSource } from "@/shell/cursor";
import { usePrecomputed } from "@/shell/usePrecomputed";
import { DATA_COLOR } from "@/viewer/styles";
import { useChromeMargin } from "@/viewer/useChromeMargin";
import { useSize } from "@/viewer/useSize";
import { useZoneHover } from "@/viewer/useZoneHover";
import { ZoneTooltip } from "@/viewer/ZoneTooltip";

import { type ActiveFront, analysisFront } from "./activeFront";
import {
  addBasemap,
  BACKGROUND_IMAGES,
  type Background,
  type BackgroundImage,
  backgroundOptions,
  defaultBackground,
  IGN_LAYER,
  mapStyle,
} from "./basemap";
import { BasemapPicker } from "./BasemapPicker";
import { loadBurnedAreaImage } from "./burnedAreaImage";
import {
  clearView,
  closeZoom,
  type FlightCamera,
  FOCUS_FIT_MAX_ZOOM,
  FRAME_PADDING_PX,
  type Screen,
  roadBox,
  settlementBox,
  settlementView,
  type ZoneCamera,
} from "./camera";
import {
  acknowledgeCamera,
  type MapCamera,
  useRequestedCamera,
} from "./cameraMessage";
import { Compare } from "./compare/Compare";
import { type CompareSides, defaultSides } from "./compare/sides";
import {
  anchored,
  DECK_ANCHOR,
  drapeDeckLayers,
  exposeTransform,
  pickOnTerrain,
} from "./drape";
import { BASEMAP_LAYER, RELIEF_SHADE } from "./ground";
import { labelPixelRatio, lineLabel } from "./labels";
import { LayersMenu } from "./LayersMenu";
import { Legend } from "./Legend";
import {
  availableLayers,
  firePerimeterLine,
  type LayerToggles,
  MAP_INITIAL,
  okLayer,
  useLayerToggles,
} from "./mapControls";
import {
  distanceRings,
  gridLines,
  mainFireBounds,
  mapGroups,
  mapLayers,
  RING_KM,
} from "./mapLayers";
import { footprintBounds, type LonLat } from "./mercator";
import { useNearbyMarks } from "./NearbyMarks";
import { roadPoints, useRoadMarks } from "./RoadMarks";
import { passes, Sliders, useThreshold } from "./Sliders";
import { useStepLayers } from "./StepLayers";
import {
  IMAGE_STEP,
  type MapStep,
  pairToggles,
  roadOpacity,
  stepLayers,
  stepWind,
} from "./stepView";
import {
  addRelief,
  CAMERA_OPTIONS,
  DemTiles,
  findRelief,
  followPitch,
  followSky,
  groundAt,
  type Relief,
  reliefReader,
  centerOnTerrain,
  settleTarget,
  TILE_LOD,
} from "./terrain";
import type { MapViewControl } from "./ViewTabs";
import { createWindLayers, WIND_ALOFT, WIND_GROUND } from "./wind/layers";
import type { WindLevel } from "./wind/wind";
import { fireZones } from "./zones";

// MapLibre busca su worker junto a su propio módulo, y Vite lo empaqueta en otro sitio: se le dice dónde está.
setWorkerUrl(workerUrl);

/** Lo elegido en la lista o en el mapa: un núcleo, una zona o una carretera, por su índice en la lista
 *  del análisis; null sin nada. Vive en App: el mismo tipo se declara allí, sin importarlo de aquí. */
export type MapSelection = {
  kind: "settlement" | "zone" | "road";
  index: number;
} | null;

interface MapViewProps {
  analysis: Analysis;
  url: string;
  /** Lo elegido: el mapa vuela a ello y lo resalta. Otro objeto con lo mismo vuelve a volar («Centrar»). */
  selection?: MapSelection;
  /** Al pulsar una marca del mapa, lo que elige; null con ⌂. */
  onSelect?: (selection: MapSelection) => void;
  /** La posición bajo el cursor, en grados, o null al salir del mapa: la barra de estado la enseña. */
  onCursor?: (position: { lng: number; lat: number } | null) => void;
  /** La vista del mapa y cómo se cambia, para 2D | 3D de la cabecera, con cada cambio; null al desmontarse. */
  onViewControl?: (control: MapViewControl | null) => void;
  /** La cámara del mapa: un solo vuelo para las zonas, lo elegido, 2D | 3D y ⌂, y la órbita. */
  zoneCamera: ZoneCamera;
  /** El paso de la línea de tiempo: un día anterior, la imagen o unas horas modeladas; sin ella, la imagen. El
   *  mapa pinta las capas de ese paso. */
  step?: MapStep;
}

/** Lo más cerca. La ortofoto llega a z14, y más cerca MapLibre la amplía: a z16, un píxel de 20 m de la imagen
 *  del reto ocupa unos 22 px de pantalla. */
const MAX_ZOOM = 16;
/** La vista 3D sin nada elegido: algo girada y a 60°, desde donde está la cámara (la maqueta del cliente final). Con
 *  algo elegido, la de elegirlo en 3D: un núcleo, a 58°. */
const VIEW_3D = { pitch: 60, turn: -15 };
const FOCUS_PITCH = 58;
/** El cielo, detrás del mapa: el de MapLibre es transparente y el relieve tapa este degradado donde sube, así que las
 *  montañas no se cortan. Una franja de niebla justo encima del horizonte esconde dónde acaba el suelo, y de ahí sale
 *  el cielo. `--horizon-y`, la altura del horizonte, la pone `followSky`. */
const SKY_BACKGROUND = {
  background:
    "linear-gradient(to bottom, var(--mapa-cielo) 0, var(--mapa-cielo) calc(var(--horizon-y, -400px) - 240px), " +
    "var(--mapa-niebla) calc(var(--horizon-y, -400px) - 40px), var(--mapa-niebla) 100%)",
};
/** Por qué no hay 3D, mientras se busca el relieve y si no lo hay. */
const NO_3D = {
  searching: "Buscando el relieve…",
  missing:
    "Sin relieve: va con el fondo de mapa (fuente externa basemap) y sale de `uv run scripts/descargar_relieve.py` " +
    "o, con conexión, de las teselas de relieve en línea",
};
/** La atribución de partida del ⓘ del mapa, que se queda plegado: las de la ortofoto y el relieve se suman al llegar,
 *  y la barra de estado cita las fuentes. */
const CREDIT = "Sentinel-2 (ESA/Copernicus)";

const imageLayerId = (image: BackgroundImage) => `image-${image}`;
/** El área quemada: su relleno en una imagen (`burnedAreaImage.ts`), la línea punteada de sus trozos sueltos (el nivel
 *  bajo), la discontinua del nivel probable, con «Niveles de confianza», y la del perímetro del
 *  incendio, con su halo. */
const BURNED_FILL = "burned-area-fill";
/** Las zonas que se salvaron: otra imagen, debajo del relleno del área quemada. */
const SAVED_FILL = "saved-zones-fill";
const LOOSE_PIECES = "burned-area-loose-pieces";
const BURNED_LEVELS = "burned-area-levels";
const FIRE_PERIMETER_HALO = "fire-perimeter-halo";
const FIRE_PERIMETER = "fire-perimeter";
/** El perímetro del incendio del par, discontinuo, de referencia en un día anterior. */
const FIRE_PERIMETER_REFERENCE = "fire-perimeter-reference";
/** El frente activo, en rojo encima del fuego activo, con su halo. */
const ACTIVE_FRONT = "active-front";
const ACTIVE_FRONT_HALO = "active-front-halo";
/** La cuadrícula y los anillos de distancia, en una sola fuente, con sus rótulos. */
const REFERENCE = "reference";
const GRID = "grid";
const RINGS = "distance-rings";
const RING_LABELS = "distance-ring-labels";
const BURNED_COLOR = `rgb(${DATA_COLOR.burned_area.join(", ")})`;
const LINE_LAYOUT = { "line-join": "round", "line-cap": "round" } as const;
const NOTHING: GeoJSON.FeatureCollection = {
  type: "FeatureCollection",
  features: [],
};

/** Las zonas de un nivel de unos contornos en lon/lat, en GeoJSON para MapLibre. */
function levelFeatures(
  contours: Contours["lonlat"],
  level: "high" | "low",
): GeoJSON.FeatureCollection {
  return {
    type: "FeatureCollection",
    features: (contours?.features ?? []).filter(
      (f) => f.properties.level === level,
    ),
  };
}

/** Pone en el mapa recién cargado nuestras fuentes y capas de MapLibre, vacías y escondidas, de abajo arriba y debajo de
 *  las de deck.gl: las imágenes de fondo, el relleno del área quemada, la cuadrícula y los anillos, y sus líneas. Así
 *  sus datos llegan cuando sea, y solo cambian sus datos y lo que se ve. `corners`: la huella, que sitúa las imágenes
 *  hasta que llegan. */
function addAnalysisLayers(map: MapLibreMap, corners: LonLat[]) {
  const [[west, south], [east, north]] = footprintBounds(corners);
  const coordinates: [LonLat, LonLat, LonLat, LonLat] = [
    [west, north],
    [east, north],
    [east, south],
    [west, south],
  ];
  // Las capas de deck.gl (el fuego activo, el humo, el área nueva) van justo debajo del ancla: lo de aquí, debajo de
  // ellas, salvo el frente activo, encima.
  map.addLayer({ id: DECK_ANCHOR, type: "background", layout: { visibility: "none" } });
  const below = DECK_ANCHOR;
  const layout = { visibility: "none" } as const;
  for (const id of [
    ...BACKGROUND_IMAGES.map(imageLayerId),
    SAVED_FILL,
    BURNED_FILL,
  ]) {
    map.addSource(id, { type: "image", coordinates });
    map.addLayer(
      {
        id,
        type: "raster",
        source: id,
        layout,
        paint: { "raster-fade-duration": 0 },
      },
      below,
    );
  }
  for (const id of [LOOSE_PIECES, BURNED_LEVELS, FIRE_PERIMETER])
    map.addSource(id, { type: "geojson", data: NOTHING });
  const line = (id: string, source: string, paint: object, filter?: unknown[]) =>
    map.addLayer(
      {
        id,
        type: "line",
        source,
        layout: { ...LINE_LAYOUT, ...layout },
        paint,
        ...(filter ? { filter: filter as never } : {}),
      },
      below,
    );
  map.addSource(REFERENCE, { type: "geojson", data: NOTHING });
  const of = (kind: string) => ["==", ["get", "kind"], kind];
  line(GRID, REFERENCE, { "line-color": "rgba(232, 234, 236, 0.16)", "line-width": 0.8 }, of("grid"));
  line(
    RINGS,
    REFERENCE,
    { "line-color": "rgba(232, 234, 236, 0.7)", "line-width": 1.2, "line-dasharray": [4, 3] },
    of("ring"),
  );
  for (const km of RING_KM)
    map.addImage(`ring-${km}`, lineLabel(`${km} km`), { pixelRatio: labelPixelRatio() });
  map.addLayer(
    {
      id: RING_LABELS,
      type: "symbol",
      source: REFERENCE,
      filter: of("ring") as never,
      layout: {
        ...layout,
        "symbol-placement": "line",
        "symbol-spacing": 2200,
        "icon-image": ["concat", "ring-", ["to-string", ["get", "km"]]],
        "icon-rotation-alignment": "viewport",
        "icon-pitch-alignment": "viewport",
        "icon-padding": 4,
      },
    },
    below,
  );
  line(LOOSE_PIECES, LOOSE_PIECES, {
    "line-color": BURNED_COLOR,
    "line-width": 2,
    "line-dasharray": [1, 1.5],
  });
  line(BURNED_LEVELS, BURNED_LEVELS, {
    "line-color": BURNED_COLOR,
    "line-width": 1.5,
    "line-dasharray": [2, 2],
  });
  line(FIRE_PERIMETER_HALO, FIRE_PERIMETER, {
    "line-color": "#000000",
    "line-width": 6,
    "line-opacity": 0.4,
    "line-blur": 1.5,
  });
  line(FIRE_PERIMETER_REFERENCE, FIRE_PERIMETER, {
    "line-color": BURNED_COLOR,
    "line-width": 1.6,
    "line-opacity": 0.85,
    "line-dasharray": [2.5, 2],
  });
  line(FIRE_PERIMETER, FIRE_PERIMETER, {
    "line-color": BURNED_COLOR,
    "line-width": 2.5,
  });
  // El frente activo, encima del fuego activo (el grupo de deck.gl) y debajo de las marcas, que llegan después.
  map.addSource(ACTIVE_FRONT, { type: "geojson", data: NOTHING });
  for (const [id, paint] of [
    [ACTIVE_FRONT_HALO, { "line-color": "rgba(0, 0, 0, 0.6)", "line-width": 6 }],
    [ACTIVE_FRONT, { "line-color": "#ef1d1d", "line-width": 3 }],
  ] as const)
    map.addLayer({ id, type: "line", source: ACTIVE_FRONT, layout: { ...LINE_LAYOUT, ...layout }, paint });
}

/** Lo que se ve de nuestras capas de MapLibre. */
interface View {
  firePerimeter: boolean;
  /** El perímetro del par, discontinuo, en un día anterior. */
  perimeterReference: boolean;
  front: boolean;
  burned: boolean;
  saved: boolean;
  levels: boolean;
  hideLow: boolean;
  grid: boolean;
  rings: boolean;
  opacity: number;
  background: Background | null;
}

/** Pone lo que se ve en nuestras capas de MapLibre. */
function applyView(
  map: MapLibreMap,
  { firePerimeter, perimeterReference, front, burned, saved, levels, hideLow, grid, rings, opacity, background }: View,
) {
  const show = (id: string, on: boolean) =>
    map.setLayoutProperty(id, "visibility", on ? "visible" : "none");
  for (const image of BACKGROUND_IMAGES)
    show(imageLayerId(image), background === image);
  show(BURNED_FILL, burned);
  show(SAVED_FILL, saved);
  map.setPaintProperty(SAVED_FILL, "raster-opacity", opacity);
  map.setPaintProperty(BURNED_FILL, "raster-opacity", opacity);
  show(LOOSE_PIECES, burned && !hideLow);
  show(BURNED_LEVELS, burned && levels);
  show(FIRE_PERIMETER_HALO, firePerimeter);
  show(FIRE_PERIMETER, firePerimeter);
  show(FIRE_PERIMETER_REFERENCE, perimeterReference);
  show(ACTIVE_FRONT_HALO, front);
  show(ACTIVE_FRONT, front);
  show(GRID, grid);
  show(RINGS, rings);
  show(RING_LABELS, rings);
}

/** La pantalla del mapa, para saber dónde está la cámara (`clearView`). */
function screenOf(map: MapLibreMap): Screen {
  return { height: map.getCanvas().clientHeight, fovDeg: map.getVerticalFieldOfView() };
}

/** Las esquinas de la caja alrededor de `center` que puede cruzar la línea de visión: la de la distancia de la cámara al
 *  centro a ese zoom, a cada lado. Con ellas se lee el relieve de z10 que hace falta. */
function sightBox(map: MapLibreMap, [lon, lat]: LonLat, zoom: number): LonLat[] {
  const { height, fovDeg } = screenOf(map);
  const metersPerPx = (40_075_016.7 * Math.cos((lat * Math.PI) / 180)) / (512 * 2 ** zoom);
  const meters = ((0.5 * height) / Math.tan(((fovDeg / 2) * Math.PI) / 180)) * metersPerPx;
  const [dLon, dLat] = [meters / (111_320 * Math.cos((lat * Math.PI) / 180)), meters / 111_320];
  return [
    [lon, lat],
    [lon - dLon, lat - dLat],
    [lon + dLon, lat - dLat],
    [lon + dLon, lat + dLat],
    [lon - dLon, lat + dLat],
  ];
}

/** Todo apagado: las capas del análisis mientras se compara (la maqueta del cliente final). */
const ALL_OFF = Object.fromEntries(Object.keys(MAP_INITIAL).map((key) => [key, false])) as unknown as LayerToggles;

/** Las capas precalculadas del par, como las carga la pantalla (`usePrecomputed`): el par se busca en la
 *  galería, que el mapa lee aparte. Null mientras cargan o si el par no las tiene. */
function usePrecomputedLayers(analysis: Analysis) {
  const [gallery, setGallery] = useState<GalleryEntry[]>([]);
  useEffect(() => {
    let alive = true;
    loadGallery().then(
      (entries) => alive && setGallery(entries),
      () => {}, // sin galería, sin capas precalculadas
    );
    return () => {
      alive = false;
    };
  }, []);
  return usePrecomputed(analysis, gallery);
}

/** Los iconos del carril y de los controles del mapa, como los de la maqueta del cliente final. */
const ICON = {
  layers: "M12 4 20 8 12 12 4 8z M4 12l8 4 8-4M4 16l8 4 8-4",
  basemap: "M4 5h16v14H4z M4 16l5-5 4 4 3-3 4 4",
  compare: "M4 5h16v14H4z M12 3v18",
  home: "M4 11 12 4l8 7M6 9.5V20h4.5v-5.5h3V20H18V9.5",
  zoomIn: "M12 5v14M5 12h14",
  zoomOut: "M5 12h14",
};

function Icon({ path }: { path: string }) {
  return (
    <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
      <path
        d={path}
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinejoin="round"
        strokeLinecap="round"
      />
    </svg>
  );
}

/** El mapa de la variante B de la maqueta del cliente final: MapLibre GL a toda la ventana, con la ortofoto PNOA
 *  de fondo y, encima, el área quemada en una imagen con la línea del perímetro del incendio, las capas de deck.gl del
 *  fuego activo, el humo y el área nueva (`mapLayers`), y los núcleos como símbolos de WebGL (`NearbyMarks`). La
 *  interfaz flota encima, y lo que tapa llega en las variables `--cromo-*`, que son el padding de la cámara: lo
 *  enfocado queda en medio del área libre y es el centro de giro. Encima del mapa, sus controles: el carril (Capas y
 *  Comparar; en el móvil, también Fondo, 2D | 3D y ⌂), el menú Capas, la leyenda centrada en el bloque de abajo
 *  (`--leyenda-*`) y, a su derecha, «Fondo» con ⌂, el zoom y la brújula encima. 2D | 3D van en la barra de arriba: el
 *  mapa les dice su vista (`onViewControl`). Se abre en 2D, encuadrado en el incendio principal (`mainFireBounds`).
 *  Sin capas de texto de MapLibre, que necesitarían glifos sin conexión.
 *
 *  La cámara (`camera.ts`) tiene un solo vuelo, que corta el que hubiera: lo elegido (`selection`), 2D | 3D, ⌂ y las
 *  zonas, que además orbitan. En 3D, el centro de la cámara va a la altura del relieve: en los vuelos y, tras moverla
 *  a mano, al pararse (`settle`); lo enfocado se mira por un rumbo sin montañas delante (`clearView`). Una cámara
 *  que manda la presentación se pone en cuanto el mapa sabe si hay relieve, con el centro a 0 m. */
export function MapView({
  analysis,
  url,
  selection = null,
  onSelect,
  onCursor,
  onViewControl,
  zoneCamera,
  step = IMAGE_STEP,
}: MapViewProps) {
  const { ref, width, height } = useSize<HTMLDivElement>();
  /** El margen de la interfaz sobre el mapa: el padding de la cámara, que hace de lo enfocado el centro del
   *  área libre y el centro de giro. Cambia con el evento `cromo`; sin la interfaz de B, sin margen. */
  const margin = useChromeMargin();
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<MapLibreMap | null>(null);
  const overlay = useRef<MapboxOverlay | null>(null);
  const [loaded, setLoaded] = useState(false);
  /** El relieve: undefined mientras se busca, null si no hay. */
  const [relief, setRelief] = useState<Relief | null>();
  /** El relieve de z10, leído en el navegador para la cámara (`DemTiles`); null sin relieve. */
  const dem = useRef<DemTiles | null>(null);
  /** Si la cámara está inclinada: la vista 3D. */
  const [terrainView, setTerrainView] = useState(false);
  /** La vista que se quiere, 2D o 3D: la de 2D | 3D o, si la inclina la persona, la de la cámara. Con ella se vuela a lo
   *  elegido, también a medio vuelo de una a otra. */
  const wants3d = useRef(false);
  /** Cuenta las peticiones de cámara (lo elegido, 2D | 3D, ⌂): tras leer el relieve, solo vuela la última. */
  const requests = useRef(0);
  /** Las veces que han cambiado las capas de deck.gl: MapLibre vuelve a pintar las teselas del relieve con cada una. */
  const revision = useRef(0);
  /** La miniatura de la ortofoto: undefined mientras se busca, null si no hay. */
  const [orthophoto, setOrthophoto] = useState<string | null>();
  /** El fondo que elige la persona; null hasta que elige. */
  const [chosen, setChosen] = useState<Background | null>(null);
  /** Capas y Fondo, abiertos o no: los abren el carril, las teclas L y F y, Fondo, su botón. */
  const [layersOpen, setLayersOpen] = useState(false);
  const [basemapOpen, setBasemapOpen] = useState(false);
  const layersButton = useRef<HTMLButtonElement>(null);
  const basemapButton = useRef<HTMLButtonElement>(null);
  const compass = useRef<SVGSVGElement>(null);
  /** Lo elegido y a quién avisar, al día para lo que se llama desde MapLibre y el teclado. */
  const latest = useRef({ selection, onSelect });
  useEffect(() => {
    latest.current = { selection, onSelect };
  });

  const toggles = useLayerToggles(MAP_INITIAL);
  const { shown, opacity, smokeStrength } = toggles;
  const { threshold: chosenThreshold, setThreshold } = useThreshold();
  // El umbral de confianza solo vale con «Niveles de confianza» encendido: apagado, se ve todo.
  const threshold = shown.levels ? chosenThreshold : "low";
  const hideLow = threshold !== "low";
  /** Las capas precalculadas del par: las carreteras, el viento, la propagación y los días anteriores. */
  const precomputed = usePrecomputedLayers(analysis);
  const roadList = precomputed?.roads?.roads.length ? precomputed.roads.roads : null;
  const available = useMemo(
    () =>
      availableLayers(analysis, false, "lonlat", {
        roads: roadList !== null,
        wind: Boolean(precomputed?.wind),
      }),
    [analysis, roadList, precomputed?.wind],
  );
  /** Comparar con cortina: los dos lados mientras se compara; null, sin comparar. */
  const [sides, setSides] = useState<CompareSides | null>(null);
  const comparing = sides !== null;
  /** Lo encendido y el paso que pinta el mapa: al comparar, nada del análisis, en la imagen (sin las capas de un día
   *  ni las de lo modelado). Todo lo que se ve sale de estos dos. */
  const layersNow = comparing ? ALL_OFF : shown;
  const stepNow = comparing ? IMAGE_STEP : step;
  /** Lo que se ve de cada capa del par en el paso (`pairToggles`). */
  const visible = useMemo(() => pairToggles(stepNow, layersNow), [stepNow, layersNow]);
  const on = (layer: keyof typeof shown) => visible[layer] && available.has(layer);
  const enabled = useMemo(
    () =>
      new Set(
        analysis.layers
          .filter(
            (l) =>
              (l.kind === "active_fire" && visible.fire) ||
              (l.kind === "smoke" && visible.smoke),
          )
          .map((l) => l.id),
      ),
    [analysis, visible.fire, visible.smoke],
  );
  const groups = useMemo(
    () =>
      mapGroups(analysis, enabled, hideLow).map((g) =>
        g.level && !passes(g.level, threshold) ? { ...g, visible: false } : g,
      ),
    [analysis, enabled, hideLow, threshold],
  );
  const layers = useMemo(
    () =>
      mapLayers(analysis, groups, {
        levels: shown.levels,
        opacity,
        newArea: visible.newArea,
        contextShown: { water: visible.water, urban: visible.urban },
        smokeStrength,
      }),
    [
      analysis,
      groups,
      shown.levels,
      opacity,
      visible.newArea,
      visible.water,
      visible.urban,
      smokeStrength,
    ],
  );
  // Con el relieve, deck.gl ve sus capas sobre el plano del mar: las zonas se buscan en el punto del relieve.
  const zones = useZoneHover((x, y) =>
    map.current?.getTerrain()
      ? pickOnTerrain(map.current, groups, x, y)
      : (overlay.current?.pickMultipleObjects({ x, y }) ?? []),
  );
  const fireZoneList = useMemo(() => fireZones(analysis), [analysis]);
  const propagation = precomputed?.propagation ?? null;
  /** Lo que los rótulos de los núcleos saben además: bajo el humo y la llegada del fuego modelado. */
  const settlementMarks = useMemo(
    () => ({
      underSmoke: underSmoke(analysis),
      arrivals: arrivals(analysis.nearby?.settlements ?? [], propagation),
      start: propagation?.start_utc ?? null,
    }),
    [analysis, propagation],
  );
  useNearbyMarks(
    loaded ? map.current : null,
    analysis,
    on("nearby"),
    selection?.kind === "settlement" ? selection.index : null,
    (index) => latest.current.onSelect?.({ kind: "settlement", index }),
    settlementMarks,
    stepNow,
  );
  useRoadMarks(
    loaded ? map.current : null,
    roadList,
    on("roads"),
    roadOpacity(stepNow),
    selection?.kind === "road" ? selection.index : null,
    (index) => latest.current.onSelect?.({ kind: "road", index }),
  );
  const camera = useRequestedCamera();

  const corners = analysis.georeference?.corners_lonlat;
  /** El encuadre de partida y de ⌂: el incendio principal y, sin él, la huella. */
  const startBounds = useMemo(
    () =>
      mainFireBounds(analysis) ?? (corners ? footprintBounds(corners) : null),
    [analysis, corners],
  );
  const options = useMemo(
    () => backgroundOptions(analysis, url, orthophoto),
    [analysis, url, orthophoto],
  );
  const background =
    chosen !== null && options.some((o) => o.id === chosen)
      ? chosen
      : defaultBackground(options);
  /** En un día anterior, con una imagen de fondo, la True Color de ese día; la ortofoto no cambia (la maqueta). */
  const dayBackground = stepNow.kind === "day" && background !== null && background !== "orthophoto";
  /** El fondo que pinta el mapa principal: el elegido o, al comparar, el del lado izquierdo de la cortina. */
  const shownBackground = sides ? sides.left : background;
  const backgroundImage =
    shownBackground && shownBackground !== "orthophoto"
      ? analysis.map_images?.[shownBackground]
      : null;
  const imagesPending =
    analysis.extras?.some(
      (e) => e.name === "map_images" && e.status === "pending",
    ) ?? false;
  const burnedLonLat =
    okLayer(analysis, "burned_area")?.contours?.lonlat ?? null;
  const firePerimeter = firePerimeterLine(analysis);
  /** La línea del nivel probable se pide la primera vez que se enseña: con Ávila-Madrid son 137.000 puntos. */
  const [levelsWanted, setLevelsWanted] = useState(false);
  if (on("burned") && shown.levels && !levelsWanted) setLevelsWanted(true);
  /** Los anillos se calculan la primera vez que se encienden. */
  const [ringsWanted, setRingsWanted] = useState(false);
  if (on("rings") && !ringsWanted) setRingsWanted(true);

  /** El viento de la hora del paso: las dos capas lo piden en cada fotograma. */
  const windNow = useRef<WindGrid | null>(null);
  const windGrid = stepWind(step, precomputed);
  useEffect(() => {
    windNow.current = windGrid;
    map.current?.triggerRepaint();
  }, [windGrid]);
  /** El frente activo, calculado en el navegador tras el primer fotograma: el análisis aún no lo trae. */
  const [front, setFront] = useState<ActiveFront | null>(null);

  /** El suelo bajo un punto, sin exagerar: el de MapLibre o el de z10 (`groundAt`). */
  const ground = (at: LonLat) => (map.current ? groundAt(map.current, dem.current, at) : 0);

  // El mapa, una vez: con cada apertura, App monta otro. MapLibre sigue solo el tamaño de su contenedor.
  useEffect(() => {
    if (!container.current || !startBounds || !corners) return;
    const created = new MapLibreMap({
      container: container.current,
      style: mapStyle(),
      center: [(startBounds[0][0] + startBounds[1][0]) / 2, (startBounds[0][1] + startBounds[1][1]) / 2],
      zoom: 9,
      maxZoom: MAX_ZOOM,
      attributionControl: { compact: true, customAttribution: CREDIT },
      ...CAMERA_OPTIONS,
    });
    // El margen de la interfaz y, dentro de lo que deja libre, el incendio: antes del primer fotograma.
    created.setPadding(margin);
    created.fitBounds(startBounds, { padding: FRAME_PADDING_PX, duration: 0 });
    // El ⓘ de las atribuciones, plegado: desplegado al abrir, tapaba «Fondo».
    created
      .getContainer()
      .querySelector(".maplibregl-ctrl-attrib")
      ?.classList.remove("maplibregl-compact-show");
    exposeTransform(created);
    created.addControl(
      new ScaleControl({ unit: "metric", maxWidth: 120 }),
      "bottom-left",
    );
    // El tooltip: sin relieve, con el picking de deck.gl; con él, con el ratón de MapLibre y `pickOnTerrain`.
    const flat =
      (handler: (info: PickingInfo) => void) => (info: PickingInfo) => {
        if (!created.getTerrain()) handler(info);
      };
    const onTerrain =
      (handler: (info: PickingInfo) => void) => (e: MapMouseEvent) => {
        if (created.getTerrain())
          handler({ x: e.point.x, y: e.point.y, picked: true } as PickingInfo);
      };
    // Intercalado: deck.gl pinta dentro de MapLibre, que con el relieve lo pega a él (`drapeDeckLayers`).
    const deck = new MapboxOverlay({
      interleaved: true,
      layers: [],
      onHover: flat(zones.onHover),
      onClick: flat(zones.onClick),
    });
    created.addControl(deck);
    created.on("movestart", zones.hide); // el mapa se mueve debajo del puntero
    created.on("mousemove", (e) =>
      onCursor?.({ lng: e.lngLat.lng, lat: e.lngLat.lat }),
    );
    created.on("mousemove", onTerrain(zones.onHover));
    created.on("click", onTerrain(zones.onClick));
    created.on("mouseout", () => {
      onCursor?.(null);
      zones.hide();
    });
    // La brújula sigue al rumbo, sin tocar la página si no cambia.
    let bearing = NaN;
    created.on("move", () => {
      const now = Math.round(created.getBearing() * 10) / 10;
      if (now === bearing || !compass.current) return;
      bearing = now;
      compass.current.style.transform = `rotate(${-now}deg)`;
    });
    // Al pararse tras moverla a mano (el ratón, el dedo, la rueda, el teclado, los botones), el centro se asienta en el
    // relieve. Los movimientos de la cámara, de la presentación y del propio asiento no traen `originalEvent`.
    created.on("moveend", (e: MapLibreEvent & { originalEvent?: unknown }) => {
      if (e.originalEvent) settle(created);
    });
    const stopFollowingPitch = followPitch(created, (on) => {
      wants3d.current = on;
      setTerrainView(on);
    });
    let stopFollowingSky = () => {};
    const cancel = new AbortController();
    created.on("load", () => {
      created.setSourceTileLodParams(...TILE_LOD);
      stopFollowingSky = followSky(created);
      addAnalysisLayers(created, corners);
      // El viento, encima de la cuadrícula y debajo de los anillos, el humo y las líneas, como la maqueta; se
      // encienden con su visibilidad.
      const wind = createWindLayers(() => windNow.current);
      for (const layer of [wind.ground, wind.aloft]) {
        created.addLayer(layer, RINGS);
        created.setLayoutProperty(layer.id, "visibility", "none");
      }
      created
        .getSource<GeoJSONSource>(REFERENCE)
        ?.setData({
          type: "FeatureCollection",
          features: gridLines(corners).features.map((f) => ({ ...f, properties: { kind: "grid" } })),
        });
      setLoaded(true);
      void addBasemap(created, analysis).then((placed) => {
        if (!cancel.signal.aborted) setOrthophoto(placed?.thumbnail ?? null);
      });
      void findRelief(analysis, cancel.signal).then((found) => {
        if (cancel.signal.aborted) return;
        if (found) addRelief(created, found);
        dem.current = found ? new DemTiles(reliefReader(found)) : null;
        setRelief(found);
      });
    });
    map.current = created;
    overlay.current = deck;
    return () => {
      cancel.abort();
      stopFollowingPitch();
      stopFollowingSky();
      onCursor?.(null);
      created.remove();
      map.current = null;
      overlay.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- el mapa se crea una vez por apertura
  }, []);

  useEffect(() => {
    const m = map.current;
    const deck = overlay.current;
    if (!deck) return;
    // Con el mapa cargado, debajo del ancla (`anchored`), que se pone al cargar.
    deck.setProps({ layers: loaded ? anchored(layers) : [] });
    if (m && loaded) drapeDeckLayers(m, deck, ++revision.current);
  }, [layers, loaded]);

  // La imagen del área quemada, pintada fuera del hilo principal con cada análisis.
  useEffect(() => {
    const m = map.current;
    if (!m || !loaded) return;
    const cancel = new AbortController();
    for (const [id, saved] of [
      [BURNED_FILL, false],
      [SAVED_FILL, true],
    ] as const) {
      loadBurnedAreaImage(analysis, cancel.signal, {
        saved,
        onlyHigh: threshold === "high",
      }).then(
        (painted) => {
          if (!painted || cancel.signal.aborted) return;
          const image = new ImageData(
            painted.data as Uint8ClampedArray<ArrayBuffer>,
            painted.width,
            painted.height,
          );
          m.getSource<ImageSource>(id)?.updateImage({
            image,
            coordinates: painted.coordinates,
          });
        },
        () => {}, // el mapa se ha cerrado
      );
    }
    return () => cancel.abort();
  }, [loaded, analysis, threshold]);

  // Las líneas: la del perímetro del incendio, la de los trozos sueltos y, cuando se pide, la del
  // nivel probable.
  useEffect(() => {
    const m = map.current;
    if (!m || !loaded) return;
    const line: GeoJSON.Feature | null = firePerimeter
      ? {
          type: "Feature",
          geometry: firePerimeter as GeoJSON.MultiPolygon,
          properties: {},
        }
      : null;
    m.getSource<GeoJSONSource>(FIRE_PERIMETER)?.setData(line ?? NOTHING);
  }, [loaded, firePerimeter]);
  useEffect(() => {
    if (loaded)
      map.current
        ?.getSource<GeoJSONSource>(LOOSE_PIECES)
        ?.setData(levelFeatures(burnedLonLat, "low"));
  }, [loaded, burnedLonLat]);
  useEffect(() => {
    if (!loaded || !levelsWanted) return;
    map.current
      ?.getSource<GeoJSONSource>(BURNED_LEVELS)
      ?.setData(levelFeatures(burnedLonLat, "high"));
  }, [loaded, levelsWanted, burnedLonLat]);
  // La cuadrícula, con el mapa; los anillos, la primera vez que se encienden: alrededor de todo el fuego activo.
  useEffect(() => {
    const m = map.current;
    if (!m || !loaded || !ringsWanted || !corners) return;
    const fire = (okLayer(analysis, "active_fire")?.contours?.lonlat?.features ?? []).flatMap(
      (f) => f.geometry.coordinates as LonLat[][][],
    );
    m.getSource<GeoJSONSource>(REFERENCE)?.setData({
      type: "FeatureCollection",
      features: [
        ...gridLines(corners).features.map((f) => ({ ...f, properties: { kind: "grid" } })),
        ...distanceRings(fire).features.map((f) => ({ ...f, properties: { kind: "ring", km: f.properties.km } })),
      ],
    });
  }, [loaded, ringsWanted, analysis, corners]);

  // La imagen del fondo elegido se pide la primera vez que se elige. Las imágenes llegan con su extra, que puede
  // terminar con el mapa ya abierto.
  useEffect(() => {
    const m = map.current;
    if (
      !loaded ||
      !m ||
      !shownBackground ||
      shownBackground === "orthophoto" ||
      !backgroundImage
    )
      return;
    const source = m.getSource<ImageSource>(imageLayerId(shownBackground));
    const imageUrl = resolveAsset(url, backgroundImage.path);
    if (source && source.url !== imageUrl) {
      source.updateImage({
        url: imageUrl,
        coordinates: backgroundImage.corners_lonlat as [
          LonLat,
          LonLat,
          LonLat,
          LonLat,
        ],
      });
    }
  }, [loaded, shownBackground, backgroundImage, url]);

  const perimeterShown = on("firePerimeter");
  const referenceShown = available.has("firePerimeter") && stepLayers(stepNow, layersNow).perimeterReference;
  const frontShown = on("fire");
  const burnedShown = on("burned");
  const savedShown = on("saved");
  const gridShown = on("grid");
  const ringsShown = on("rings");
  const windGroundShown = on("windGround");
  const windAloftShown = on("windAloft");
  /** El viento bajo el cursor lo lee el pie, no la leyenda, que cambiaba de ancho al mover el ratón: aquí se
   *  publican la malla de la hora del paso y los niveles con su capa encendida. */
  useEffect(() => {
    const levels: WindLevel[] = [];
    if (windGroundShown) levels.push("ground");
    if (windAloftShown) levels.push("aloft");
    setCursorWindSource(windGrid && levels.length ? { grid: windGrid, levels } : null);
  }, [windGrid, windGroundShown, windAloftShown]);
  useEffect(() => () => setCursorWindSource(null), []);
  useEffect(() => {
    const m = map.current;
    if (!m || !loaded) return;
    applyView(m, {
      firePerimeter: perimeterShown,
      perimeterReference: referenceShown,
      front: frontShown,
      burned: burnedShown,
      saved: savedShown,
      levels: shown.levels,
      hideLow,
      grid: gridShown,
      rings: ringsShown,
      opacity,
      background: dayBackground ? null : shownBackground,
    });
    m.setLayoutProperty(WIND_GROUND, "visibility", windGroundShown ? "visible" : "none");
    m.setLayoutProperty(WIND_ALOFT, "visibility", windAloftShown ? "visible" : "none");
  }, [
    loaded,
    perimeterShown,
    referenceShown,
    frontShown,
    burnedShown,
    savedShown,
    shown.levels,
    hideLow,
    gridShown,
    ringsShown,
    windGroundShown,
    windAloftShown,
    opacity,
    shownBackground,
    dayBackground,
  ]);

  // El frente activo, la primera vez tras abrir: ~0,1 s con Ávila-Madrid, fuera del primer fotograma.
  useEffect(() => {
    if (!loaded) return;
    const timer = setTimeout(() => setFront(analysisFront(analysis)), 0);
    return () => clearTimeout(timer);
  }, [loaded, analysis]);
  useEffect(() => {
    if (!loaded || !front) return;
    map.current?.getSource<GeoJSONSource>(ACTIVE_FRONT)?.setData({
      type: "Feature",
      geometry: { type: "MultiLineString", coordinates: front.lines },
      properties: {},
    });
  }, [loaded, front]);

  // Las capas propias del paso de la línea de tiempo: las de un día anterior y las de lo modelado.
  useStepLayers(
    loaded ? map.current : null,
    precomputed,
    stepNow,
    layersNow,
    { opacity, smoke: smokeStrength },
    dayBackground,
    { fills: SAVED_FILL, grid: GRID, deck: DECK_ANCHOR },
  );

  /** El encuadre de partida: el incendio principal dentro del área libre, en 2D y con el norte arriba. */
  function startCamera(m: MapLibreMap): FlightCamera {
    const fit = startBounds
      ? m.cameraForBounds(startBounds, { padding: FRAME_PADDING_PX })
      : undefined;
    const { lng, lat } = LngLat.convert(fit?.center ?? m.getCenter());
    return {
      center: [lng, lat],
      zoom: fit?.zoom ?? m.getZoom(),
      pitch: 0,
      bearing: 0,
    };
  }

  /** En 3D, al pararse tras moverla a mano, el centro sobre el relieve bajo el centro de la vista, sin mover la cámara
   *  (`centerOnTerrain`): antes subía o bajaba sola cientos de metros al soltarla. */
  function settle(m: MapLibreMap) {
    if (m.getPitch() <= 0 || !m.getTerrain() || map.current !== m) return;
    const anchor = centerOnTerrain(m);
    if (anchor) zoneCamera.settle(anchor);
  }

  /** Al llegar a lo elegido en 3D, en cuanto MapLibre ha pintado lo de alrededor: el centro a la altura del relieve
   *  pintado (`settleTarget`), en 0,4 s, para que lo elegido quede en medio del área libre; es el final del vuelo. */
  function settleWhenDrawn(m: MapLibreMap) {
    m.once("idle", async () => {
      if (m.getPitch() <= 0 || !m.getTerrain()) return;
      const { lng, lat } = m.getCenter();
      await dem.current?.load([[lng, lat]]);
      if (map.current !== m) return;
      const target = settleTarget(m, (at) => groundAt(m, dem.current, at));
      if (target !== null) zoneCamera.settleTo(target);
    });
  }

  /** Vuela con la cámara; si aún no está enganchada (se busca el relieve), salta. */
  function fly(m: MapLibreMap, target: FlightCamera, onArrive?: () => void) {
    if (zoneCamera.flyTo(target, { onArrive })) return;
    m.jumpTo(target);
    onArrive?.();
  }

  /** ⌂: el encuadre de partida, en 2D, con el mismo vuelo; deja de haber nada elegido. Al llegar, `followPitch` quita
   *  el relieve y pone el centro a 0 m. */
  function home() {
    const m = map.current;
    if (!m) return;
    requests.current++;
    wants3d.current = false;
    latest.current.onSelect?.(null);
    fly(m, startCamera(m));
  }

  /** 2D: desde arriba y con el norte arriba, con el relieve puesto hasta llegar (`followPitch`). */
  function to2d() {
    const m = map.current;
    if (!m) return;
    requests.current++;
    wants3d.current = false;
    const { lng, lat } = m.getCenter();
    fly(m, { center: [lng, lat], zoom: m.getZoom(), pitch: 0, bearing: 0 });
  }

  /** 3D: con algo elegido, el vuelo de elegirlo en 3D (de cerca y sin montañas delante); si no, inclinada a 60° y algo
   *  girada desde donde está, por un rumbo sin montañas delante, con el centro a la altura del relieve. */
  async function to3d() {
    const m = map.current;
    if (!m || !relief) return;
    wants3d.current = true;
    const chosenNow = latest.current.selection;
    if (chosenNow && chosenNow.kind !== "zone") {
      await focus(m, chosenNow);
      return;
    }
    const request = ++requests.current;
    const { lng, lat } = m.getCenter();
    const center: LonLat = [lng, lat];
    const view = { center, zoom: m.getZoom(), pitch: VIEW_3D.pitch, bearing: m.getBearing() + VIEW_3D.turn };
    await dem.current?.load(sightBox(m, center, view.zoom));
    if (map.current !== m || requests.current !== request) return;
    fly(m, clearView(center, { ...view, ground: ground(center) }, screenOf(m), ground), () => settleWhenDrawn(m));
  }

  /** El vuelo a lo elegido. Una zona, a encuadrarla inclinada y orbitándola. Un núcleo, en 3D, de cerca y mirando hacia
   *  su punto del frente por un rumbo sin montañas delante; en 2D, con su punto del frente a la vista. Una carretera, a
   *  su escudo con su tramo afectado alrededor (`roadBox`; en 3D, de cerca y sin montañas delante). */
  async function focus(m: MapLibreMap, chosenNow: NonNullable<MapSelection>) {
    const request = ++requests.current;
    const current = () => map.current === m && requests.current === request;
    if (chosenNow.kind === "zone") {
      const zone = fireZoneList[chosenNow.index];
      if (!zone) return;
      await dem.current?.load([zone.center]);
      if (current()) zoneCamera.goTo(zone);
      return;
    }
    if (chosenNow.kind === "road") {
      const road = roadList?.[chosenNow.index];
      if (!road) return;
      const threeD = wants3d.current;
      const center = road.label_lonlat;
      const fit = m.cameraForBounds(roadBox(center, roadPoints(road), threeD), {
        padding: FRAME_PADDING_PX,
        maxZoom: FOCUS_FIT_MAX_ZOOM,
      });
      const zoom = closeZoom(fit?.zoom ?? m.getZoom(), threeD);
      if (!threeD) {
        fly(m, { center, zoom, pitch: 0, bearing: m.getBearing() });
        return;
      }
      await dem.current?.load(sightBox(m, center, zoom));
      if (!current()) return;
      const view = { center, zoom, pitch: FOCUS_PITCH, bearing: m.getBearing() };
      fly(m, clearView(center, { ...view, ground: ground(center) }, screenOf(m), ground), () => settleWhenDrawn(m));
      return;
    }
    if (chosenNow.kind !== "settlement") return;
    const settlement = analysis.nearby?.settlements[chosenNow.index];
    if (!settlement) return;
    if (!wants3d.current) {
      const fit = m.cameraForBounds(settlementBox(settlement), {
        padding: FRAME_PADDING_PX,
        maxZoom: FOCUS_FIT_MAX_ZOOM,
      });
      fly(m, {
        center: settlement.lonlat,
        zoom: closeZoom(fit?.zoom ?? m.getZoom(), false),
        pitch: 0,
        bearing: m.getBearing(),
      });
      return;
    }
    const view = settlementView(settlement, { pitch: FOCUS_PITCH, bearing: m.getBearing() });
    await dem.current?.load(sightBox(m, settlement.lonlat, view.zoom));
    if (!current()) return;
    fly(
      m,
      clearView(settlement.lonlat, { ...view, ground: ground(settlement.lonlat) }, screenOf(m), ground),
      () => settleWhenDrawn(m),
    );
  }

  // La cámara, en cuanto se sabe si hay relieve: así no aparece a medio vuelo. Una zona pulsada con el mapa aún cerrado
  // vuela entonces.
  useEffect(() => {
    const m = map.current;
    if (!m || !loaded || relief === undefined) return;
    return zoneCamera.attach(m, TILE_LOD, (at) => groundAt(m, dem.current, at));
  }, [loaded, relief, zoneCamera]);

  // El margen de la interfaz, con cada cambio: por la cámara, que no para el vuelo ni la órbita; sin ella aún, al mapa.
  useEffect(() => {
    const m = map.current;
    if (m && !zoneCamera.setPadding(margin)) m.setPadding(margin);
  }, [margin, loaded, relief, zoneCamera]);

  // Lo elegido: vuela a ello. Sin nada elegido, la órbita se para.
  useEffect(() => {
    const m = map.current;
    if (!m || !loaded || relief === undefined) return;
    if (selection) void focus(m, selection);
    else if (zoneCamera.getState().motion === "orbiting") zoneCamera.stop();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- vuela con cada selección nueva, no con cada render
  }, [selection, loaded, relief]);

  // La cámara que manda la presentación, en cuanto se sabe si hay relieve: inclinada, en la vista 3D, con el centro a
  // 0 m y sin el margen de la interfaz, como la espera la presentación (`cameraMessage.ts`): con margen, la perspectiva
  // cambia y la transición ya no cuadra. El margen vuelve con el primer vuelo.
  useEffect(() => {
    const m = map.current;
    if (!m || !loaded || relief === undefined || !camera) return;
    zoneCamera.holdPadding({ top: 0, right: 0, bottom: 0, left: 0 });
    m.jumpTo({ ...camera, elevation: 0 } as MapCamera & { elevation: number });
    m.once("idle", () => acknowledgeCamera(camera));
  }, [loaded, relief, camera]);

  const no3d =
    relief === undefined
      ? NO_3D.searching
      : relief === null
        ? NO_3D.missing
        : null;

  // 2D | 3D de la barra de arriba: la vista, con cada cambio, y lo que hace cada botón; null al desmontarse.
  useEffect(() => {
    onViewControl?.({
      terrainView,
      no3dReason: no3d,
      to2d,
      to3d: () => void to3d(),
    });
    return () => onViewControl?.(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `to2d` y `to3d` leen el mapa y lo elegido al pulsarlos
  }, [onViewControl, terrainView, no3d, startBounds]);

  /** Los fondos que se comparan, en el orden de «Fondo». */
  const compareSides = useMemo(() => options.map((o) => o.id), [options]);
  const canCompare = loaded && background !== null && compareSides.length > 1;
  /** Comparar, con el carril o con C: a la izquierda, el fondo de ahora; las capas del análisis se apagan y
   *  «Fondo» se esconde. Al salir vuelven las capas y el fondo de antes, no el del lado izquierdo. */
  function toggleCompare() {
    if (sides) {
      setSides(null);
      return;
    }
    if (!canCompare || !background) return;
    setLayersOpen(false);
    setBasemapOpen(false);
    setSides(defaultSides(background, compareSides));
  }
  /** El estilo del segundo mapa para un fondo, como `estiloLado()` de la maqueta: el suelo del principal (su
   *  color y el sombreado del relieve) y, encima, la ortofoto (sus dos capas) o la imagen del lado, sin la ortofoto
   *  debajo, que costaría más que la mitad del segundo mapa. */
  const styleFor = useCallback(
    (side: Background): StyleSpecification => {
      const m = map.current;
      const sources: Record<string, SourceSpecification> = {};
      const layers: LayerSpecification[] = [];
      for (const id of ["background", RELIEF_SHADE, ...(side === "orthophoto" ? [BASEMAP_LAYER, IGN_LAYER] : [])]) {
        const layer = m?.getLayer(id)?.serialize();
        if (!m || !layer) continue;
        if ("source" in layer && typeof layer.source === "string") {
          const source = m.getSource(layer.source)?.serialize();
          if (!source) continue;
          sources[layer.source] = source;
        }
        layers.push(layer);
      }
      const image = side === "orthophoto" ? null : analysis.map_images?.[side];
      if (image) {
        sources.image = {
          type: "image",
          url: resolveAsset(url, image.path),
          coordinates: image.corners_lonlat as Corners,
        };
        layers.push({ id: "image", type: "raster", source: "image", paint: { "raster-fade-duration": 0 } });
      }
      return { version: 8, sources, layers };
    },
    [analysis, url],
  );
  // Mientras se compara, las fichas de estado se esconden y los selectores suben a su fila (`compare.css`): la marca
  // va en la raíz, sin tocar la pantalla.
  useEffect(() => {
    if (!comparing) return;
    const root = document.documentElement;
    root.dataset.comparing = "";
    return () => {
      delete root.dataset.comparing;
    };
  }, [comparing]);

  // Los atajos del mapa: T (2D | 3D), H (⌂), L (Capas), F (Fondo) y C (Comparar). No mientras se escribe.
  useEffect(() => {
    const keys = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (e.ctrlKey || e.metaKey || e.altKey || target?.closest?.("input, textarea, select, [contenteditable]")) return;
      const key = e.key.toLowerCase();
      if (key === "t" && no3d === null) {
        if (terrainView) to2d();
        else void to3d();
      } else if (key === "h") home();
      else if (key === "l") setLayersOpen((open) => !open);
      else if (key === "f" && !comparing) setBasemapOpen((open) => !open);
      else if (key === "c") toggleCompare();
    };
    window.addEventListener("keydown", keys);
    return () => window.removeEventListener("keydown", keys);
  });

  /** Zoom y brújula, como la persona: con `originalEvent`, el centro se asienta al pararse. */
  const zoomBy = (e: ReactMouseEvent, delta: number) =>
    map.current?.zoomTo(map.current.getZoom() + delta, {}, { originalEvent: e.nativeEvent });
  const north = (e: ReactMouseEvent) =>
    map.current?.resetNorth({}, { originalEvent: e.nativeEvent });

  return (
    <div ref={ref} className="map-view">
      {/* MapLibre pone `position: relative` en su contenedor: el que ocupa la caja es el de fuera. */}
      <div className="absolute inset-0">
        <div ref={container} className="h-full w-full" style={SKY_BACKGROUND} />
      </div>
      <nav className="map-rail" aria-label="Capas y vistas del mapa">
        <button
          ref={layersButton}
          type="button"
          title="Capas (L)"
          aria-label="Capas"
          aria-expanded={layersOpen}
          onClick={() => setLayersOpen(!layersOpen)}
        >
          <Icon path={ICON.layers} />
        </button>
        {!comparing && (
          <button
            ref={basemapButton}
            type="button"
            className="map-rail-mobile"
            title="Fondo (F)"
            aria-label="Fondo"
            aria-expanded={basemapOpen}
            disabled={!background}
            onClick={() => setBasemapOpen(!basemapOpen)}
          >
            <Icon path={ICON.basemap} />
          </button>
        )}
        <button
          type="button"
          title="Comparar con cortina (C)"
          aria-label="Comparar"
          aria-pressed={comparing}
          disabled={!canCompare}
          onClick={toggleCompare}
        >
          <Icon path={ICON.compare} />
        </button>
        <button
          type="button"
          className="map-rail-mobile map-rail-text"
          title={no3d ?? "2D | 3D (T)"}
          aria-label={terrainView ? "Vista 2D" : "Vista 3D"}
          disabled={no3d !== null && !terrainView}
          onClick={() => (terrainView ? to2d() : void to3d())}
        >
          {terrainView ? "2D" : "3D"}
        </button>
        <button type="button" className="map-rail-mobile" title="Vista inicial (H)" aria-label="Vista inicial" onClick={home}>
          <Icon path={ICON.home} />
        </button>
        <button
          type="button"
          className="map-rail-desktop map-rail-text"
          title="Atajos de teclado (?)"
          aria-label="Atajos de teclado"
          onClick={() => document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "?", bubbles: true }))}
        >
          ?
        </button>
      </nav>
      <LayersMenu
        available={available}
        {...toggles}
        nearbyRadiusKm={Math.round((analysis.nearby?.radius_m ?? 10000) / 1000)}
        drawsActiveFront
        open={layersOpen}
        onOpenChange={setLayersOpen}
        trigger={layersButton}
      >
        <Sliders
          {...toggles}
          threshold={chosenThreshold}
          setThreshold={setThreshold}
          levels={shown.levels && available.has("levels")}
          layout="menu"
        />
      </LayersMenu>
      {layersOpen && <div className="map-veil" aria-hidden onClick={() => setLayersOpen(false)} />}
      {!analysis.map_images && imagesPending && (
        <p className="map-note">Preparando las imágenes del mapa…</p>
      )}
      <div className="map-bottom">
        <Legend
          analysis={analysis}
          available={available}
          shown={layersNow}
          background={sides ? [sides.left, sides.right] : null}
          opacity={opacity}
          smokeStrength={smokeStrength}
          threshold={threshold}
          step={stepNow}
          frontKm={front && front.km > 0 ? front.km : null}
          windUtc={windGrid?.utc ?? null}
          smokeSettlements={settlementMarks.underSmoke.some(Boolean)}
          imageDate={analysis.acquisition_date?.value ?? null}
          dayBackground={dayBackground}
        />
      </div>
      <div className="map-nav" role="group" aria-label="Navegación del mapa">
        <button type="button" title="Vista inicial (H)" aria-label="Vista inicial" onClick={home}>
          <Icon path={ICON.home} />
        </button>
        <button type="button" title="Acercar" aria-label="Acercar" onClick={(e) => zoomBy(e, 1)}>
          <Icon path={ICON.zoomIn} />
        </button>
        <button type="button" title="Alejar" aria-label="Alejar" onClick={(e) => zoomBy(e, -1)}>
          <Icon path={ICON.zoomOut} />
        </button>
        <button type="button" title="Al norte" aria-label="Al norte" onClick={north}>
          <svg ref={compass} viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
            <path d="M12 3l4 9h-8z" fill="#f87171" />
            <path d="M12 21l-4-9h8z" fill="#9ca5ae" />
          </svg>
        </button>
      </div>
      {loaded && map.current && sides && (
        <Compare
          map={map.current}
          styleFor={styleFor}
          available={compareSides}
          sides={sides}
          onChange={setSides}
        />
      )}
      {background && !comparing && (
        <div className="map-basemap">
          <BasemapPicker
            options={options}
            chosen={background}
            onChoose={setChosen}
            open={basemapOpen}
            onOpenChange={setBasemapOpen}
            trigger={basemapButton}
          />
        </div>
      )}
      {zones.hover && (
        <ZoneTooltip hover={zones.hover} width={width} height={height} />
      )}
    </div>
  );
}
