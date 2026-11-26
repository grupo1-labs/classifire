import { type ReactNode, type RefObject, useId } from "react";

import { CONTEXT_LABEL } from "@/viewer/context";
import { SMOKE_STRENGTH } from "@/viewer/styles";

import { LayerMark } from "./Legend";
import {
  type LayerToggle,
  useDropdown,
  type useLayerToggles,
} from "./mapControls";

interface LayersMenuProps extends Pick<
  ReturnType<typeof useLayerToggles>,
  "shown" | "toggle" | "smokeStrength" | "setSmokeStrength"
> {
  /** Lo que aplica al análisis: lo demás no sale. */
  available: ReadonlySet<LayerToggle>;
  /** El radio de los núcleos cercanos, en km. */
  nearbyRadiusKm?: number;
  /** Si la vista pinta el frente activo con el fuego (el mapa): entonces es «Frente activo y fuego». */
  drawsActiveFront?: boolean;
  /** Abierto o no, si lo abre otro (el carril del mapa): entonces no pinta su botón. Sin él, lo lleva él solo,
   *  con «Capas ▾» (el visor). */
  open?: boolean;
  /** Al pedir abrirlo o cerrarlo: ✕, Escape o pulsar fuera. */
  onOpenChange?: (open: boolean) => void;
  /** Lo que no cierra al pulsarlo, aunque esté fuera: el botón que lo abre. */
  trigger?: RefObject<HTMLElement | null>;
  /** Lo que va al final, dentro: los deslizadores (`Sliders`). */
  children?: ReactNode;
}

/** Lo que pone a la derecha de cada capa, en pequeño. */
const NOTE: Partial<Record<LayerToggle, string>> = {
  saved: "dentro del perímetro",
  water: "de la imagen",
  urban: "OpenStreetMap",
  rings: "2 · 5 · 10 km",
  grid: "0,1°",
  windGround: "empuja el fuego",
  windAloft: "lleva el humo",
};

/** «Capas», como la variante B de la maqueta del cliente final: opaco (semitransparente, lo de debajo se leía
 *  a través de las casillas), con la cabecera fija «Capas ✕» y el icono y la nota de cada capa, en tres grupos
 *  (Situación, Contexto y Referencia) y, dentro, los deslizadores. Se cierra con ✕, con Escape y al pulsar fuera. En el
 *  mapa lo abre el carril (`open`); en el móvil va como una hoja, con un velo detrás (`map.css`). El visor lo abre con
 *  su botón «Capas ▾», con los mismos textos. */
export function LayersMenu({
  available,
  shown,
  toggle,
  smokeStrength,
  setSmokeStrength,
  nearbyRadiusKm = 10,
  drawsActiveFront = false,
  open: controlled,
  onOpenChange,
  trigger,
  children,
}: LayersMenuProps) {
  const isControlled = controlled !== undefined;
  const { open, setOpen, root, button } = useDropdown(
    isControlled
      ? { open: controlled, onOpenChange: (next) => onOpenChange?.(next), trigger }
      : undefined,
  );
  const id = useId();

  const item = (layer: LayerToggle, text: string, note = NOTE[layer]) =>
    available.has(layer) && (
      <label key={layer}>
        <input
          type="checkbox"
          checked={shown[layer]}
          onChange={(e) => toggle(layer, e.target.checked)}
        />
        <LayerMark layer={layer} />
        <span>{text}</span>
        {note && <small>{note}</small>}
      </label>
    );
  const any = (layers: LayerToggle[]) => layers.some((l) => available.has(l));
  const context: LayerToggle[] = ["water", "urban", "windGround", "windAloft"];
  const reference: LayerToggle[] = ["rings", "grid", "levels"];

  const body = (
    <div
      ref={isControlled ? root : undefined}
      id={id}
      role="dialog"
      aria-label="Capas"
      className="map-layers"
    >
      <div className="map-layers-head">
        <span className="eyebrow">Capas</span>
        <button
          type="button"
          title="Cerrar (Esc o L)"
          aria-label="Cerrar las capas"
          onClick={() => setOpen(false)}
        >
          ✕
        </button>
      </div>
      <div role="group" aria-label="Situación">
        <span className="eyebrow">Situación</span>
        {item("firePerimeter", "Perímetro del incendio")}
        {item("burned", "Área quemada")}
        {item("saved", "Zonas que se salvaron")}
        {item("fire", drawsActiveFront ? "Frente activo y fuego" : "Fuego activo")}
        {item("smoke", "Humo")}
        {available.has("smoke") && shown.smoke && (
          <label className="map-layers-sub">
            Intensidad del humo
            <input
              type="range"
              aria-label="Intensidad del humo"
              min={SMOKE_STRENGTH.min}
              max={SMOKE_STRENGTH.max}
              step={SMOKE_STRENGTH.step}
              value={smokeStrength}
              onChange={(e) => setSmokeStrength(Number(e.target.value))}
              aria-valuetext={`${Math.round(smokeStrength * 100)} %`}
            />
          </label>
        )}
        {item("nearby", "Núcleos cercanos", `≤ ${nearbyRadiusKm} km`)}
        {item("roads", "Carreteras afectadas")}
        {item("newArea", "Área nueva desde la escena anterior")}
      </div>
      {any(context) && (
        <div role="group" aria-label="Contexto">
          <span className="eyebrow">Contexto</span>
          {item("water", CONTEXT_LABEL.water.name)}
          {item("urban", CONTEXT_LABEL.urban.name)}
          {item("windGround", "Viento a 10 m")}
          {item("windAloft", "Viento a ~1.500 m")}
        </div>
      )}
      {any(reference) && (
        <div role="group" aria-label="Referencia">
          <span className="eyebrow">Referencia</span>
          {item("rings", "Anillos de distancia")}
          {item("grid", "Cuadrícula")}
          {item("levels", "Niveles de confianza")}
        </div>
      )}
      {children}
    </div>
  );

  if (isControlled) return open ? body : null;
  return (
    <div ref={root}>
      <button
        ref={button}
        type="button"
        className="map-ctrl"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
      >
        Capas ▾
      </button>
      {open && body}
    </div>
  );
}
