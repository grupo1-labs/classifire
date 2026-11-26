/** El estado de los controles del mapa: qué se enciende en «Capas», lo que aplica a cada análisis y cómo se
 *  cierran sus desplegables. */
import {
  type RefObject,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";

import type { Analysis, Layer, LayerKind } from "@/api/types";
import { availableContextKinds } from "@/viewer/context";
import type { Space } from "@/viewer/layers";
import { SMOKE_STRENGTH } from "@/viewer/styles";

type MultiPolygon = NonNullable<NonNullable<Layer["fire_perimeter"]>["lonlat"]>;

/** Lo que se enciende y se apaga en «Capas». */
export interface LayerToggles {
  /** La línea del perímetro del incendio, aparte del área quemada (en el visor). */
  firePerimeter: boolean;
  /** El área quemada: su relleno y sus líneas, salvo la del perímetro del incendio. */
  burned: boolean;
  /** Las zonas que se salvaron: dentro del perímetro del incendio y fuera del área quemada. */
  saved: boolean;
  fire: boolean;
  smoke: boolean;
  nearby: boolean;
  /** Las carreteras afectadas, precalculadas por par: el tramo, los cortes y el escudo. */
  roads: boolean;
  newArea: boolean;
  /** Las capas de contexto: el agua y la ciudad, lo que no marcamos como quemado. */
  water: boolean;
  urban: boolean;
  /** El viento, precalculado por par: a 10 m, el que empuja el fuego; a ~1.500 m, el que lleva el humo. */
  windGround: boolean;
  windAloft: boolean;
  /** Los anillos de 2, 5 y 10 km alrededor del fuego activo; el de 10 km es el radio de los núcleos cercanos. */
  rings: boolean;
  /** La cuadrícula de 0,1°. */
  grid: boolean;
  /** «Niveles de confianza»: la trama y el trazo de cada nivel del fuego activo y la línea del nivel probable. */
  levels: boolean;
  /** Ocultar el nivel bajo: el del fuego activo y los trozos sueltos del área quemada. */
  hideLow: boolean;
}
export type LayerToggle = keyof LayerToggles;

/** Las capas al abrir el mapa, o el visor de un par sin situar, como la variante B de la maqueta del cliente
 *  final (10.ª y 11.ª versiones): encendidas, toda la Situación menos las zonas que se salvaron, y además el agua,
 *  el viento a 10 m y la cuadrícula; apagados, las zonas que se salvaron, el área nueva, la ciudad, el viento a ~1.500 m,
 *  los anillos y los niveles. El orden es el de «Capas». */
export const MAP_INITIAL: LayerToggles = {
  firePerimeter: true,
  burned: true,
  saved: false,
  fire: true,
  smoke: true,
  nearby: true,
  roads: true,
  newArea: false,
  water: true,
  urban: false,
  windGround: true,
  windAloft: false,
  rings: false,
  grid: true,
  levels: false,
  hideLow: false,
};
/** La opacidad de los rellenos al abrir el mapa, la de la maqueta. */
export const INITIAL_OPACITY = 0.8;

/** La capa de un tipo que se puede pintar (`ok`), si el análisis la trae. */
export function okLayer(
  analysis: Analysis,
  kind: LayerKind,
): Layer | undefined {
  return analysis.layers.find((l) => l.kind === kind && l.status === "ok");
}

/** La línea del perímetro del incendio en lon/lat, la que pinta el mapa, si la hay. */
export function firePerimeterLine(analysis: Analysis): MultiPolygon | null {
  return okLayer(analysis, "burned_area")?.fire_perimeter?.lonlat ?? null;
}

/** Las capas precalculadas que tiene el par, las que el análisis aún no trae. */
export interface PrecomputedAvailable {
  roads: boolean;
  wind: boolean;
}

/** Lo que aplica a un análisis, en el orden de «Capas»: sus capas con contornos en `space`; el perímetro del incendio,
 *  aparte del área quemada, y las zonas que se salvaron si traen su línea en `space`; en el mapa, los núcleos cercanos y
 *  el área nueva si los trae; las capas de contexto que traiga en `space`; en el mapa, las carreteras afectadas y el
 *  viento si el par los tiene precalculados (`precomputed`), los anillos con el fuego activo y la cuadrícula; los niveles
 *  con lo quemado o el fuego, y ocultar el nivel bajo si alguno lo tiene: el fuego activo o los trozos sueltos del área
 *  quemada. En los píxeles del visor, sin lo que va en lon/lat. Copernicus EMS ya no sale en
 *  la web: `ems` se queda para que el visor no cambie la llamada. */
export function availableLayers(
  analysis: Analysis,
  ems: boolean,
  space: Space = "lonlat",
  precomputed: PrecomputedAvailable = { roads: false, wind: false },
): Set<LayerToggle> {
  const drawn = (kind: LayerKind) => {
    const contours = okLayer(analysis, kind)?.contours;
    return (
      (space === "pixel"
        ? contours?.pixel.features
        : contours?.lonlat?.features) ?? null
    );
  };
  const [burned, fire] = [drawn("burned_area"), drawn("active_fire")];
  const perimeter = okLayer(analysis, "burned_area")?.fire_perimeter;
  const perimeterLine =
    burned !== null &&
    Boolean(space === "pixel" ? perimeter?.pixel : perimeter?.lonlat);
  const onMap = space === "lonlat";
  const contextKinds = availableContextKinds(analysis, space);
  const shown: Record<LayerToggle, boolean> = {
    firePerimeter: perimeterLine,
    burned: burned !== null,
    saved: perimeterLine,
    fire: fire !== null,
    smoke: drawn("smoke") !== null,
    nearby: onMap && (analysis.nearby?.settlements.length ?? 0) > 0,
    roads: onMap && precomputed.roads,
    newArea: onMap && Boolean(analysis.new_burned_area?.contours.lonlat),
    water: contextKinds.includes("water"),
    urban: contextKinds.includes("urban"),
    windGround: onMap && precomputed.wind,
    windAloft: onMap && precomputed.wind,
    rings: onMap && fire !== null && fire.length > 0,
    grid: onMap && analysis.georeference != null,
    levels: burned !== null || fire !== null,
    hideLow: [...(burned ?? []), ...(fire ?? [])].some(
      (f) => f.properties.level === "low",
    ),
  };
  void ems;
  return new Set(
    (Object.keys(MAP_INITIAL) as LayerToggle[]).filter((layer) => shown[layer]),
  );
}

/** El estado de «Capas»: qué se ve y la opacidad de los rellenos. `initial`: lo encendido al abrir. */
export function useLayerToggles(initial: LayerToggles = MAP_INITIAL) {
  const [shown, setShown] = useState(initial);
  const [opacity, setOpacity] = useState(INITIAL_OPACITY);
  const [smokeStrength, setSmokeStrength] = useState<number>(SMOKE_STRENGTH.max);
  const toggle = useCallback(
    (layer: LayerToggle, on: boolean) =>
      setShown((prev) => ({ ...prev, [layer]: on })),
    [],
  );
  return { shown, toggle, opacity, setOpacity, smokeStrength, setSmokeStrength };
}

/** Quien lleva el desplegable desde fuera: si está abierto, cómo se pide abrirlo o cerrarlo y el botón que lo abre, que
 *  va en otro sitio (el carril del mapa) y no cuenta como pulsar fuera. */
export interface DropdownControl {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  trigger?: RefObject<HTMLElement | null>;
}

/** Un desplegable del mapa («Capas», «Fondo»): abierto o no, y se cierra al pulsar fuera de `root` (y de su botón) o
 *  con Escape, que devuelve el foco a su botón. Lo lleva él solo o, con `control`, quien lo abre desde fuera. */
export function useDropdown(control?: DropdownControl): {
  open: boolean;
  setOpen: (open: boolean) => void;
  root: RefObject<HTMLDivElement | null>;
  button: RefObject<HTMLButtonElement | null>;
} {
  const [own, setOwn] = useState(false);
  const open = control ? control.open : own;
  const setOpen = control ? control.onOpenChange : setOwn;
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const latest = useRef({ setOpen, trigger: control?.trigger });
  useEffect(() => {
    latest.current = { setOpen, trigger: control?.trigger };
  });
  useEffect(() => {
    if (!open) return;
    const outside = (e: PointerEvent) => {
      const target = e.target as Node;
      if (root.current?.contains(target) || latest.current.trigger?.current?.contains(target)) return;
      latest.current.setOpen(false);
    };
    const escape = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      latest.current.setOpen(false);
      (latest.current.trigger?.current ?? button.current)?.focus();
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);
  return { open, setOpen, root, button };
}
