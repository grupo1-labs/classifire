// @vitest-environment jsdom
import { act, useRef, useState } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Analysis, Contours, Layer, Level } from "@/api/types";
import { makeAnalysis, makeContextLayer, makeLayer } from "@/viewer/fixtures";

import { LayersMenu } from "./LayersMenu";
import {
  availableLayers,
  type LayerToggle,
  MAP_INITIAL,
  useLayerToggles,
} from "./mapControls";

let root: Root;
let page: HTMLElement;

beforeEach(() => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  page = document.body.appendChild(document.createElement("div"));
  root = createRoot(page);
});

afterEach(() => {
  act(() => root.unmount());
  page.remove();
  vi.unstubAllGlobals();
});

const EVERYTHING: LayerToggle[] = [
  "firePerimeter",
  "burned",
  "fire",
  "nearby",
  "smoke",
  "newArea",
  "water",
  "urban",
  "rings",
  "grid",
  "levels",
  "hideLow",
];

/** El desplegable con su botón y su estado (el visor), con lo que encienden el mapa al abrir y con lo que aplica:
 *  `available`; `drawsActiveFront`, si la vista pinta el frente activo. */
function Menu({ available, drawsActiveFront }: { available: LayerToggle[]; drawsActiveFront?: boolean }) {
  const toggles = useLayerToggles(MAP_INITIAL);
  return (
    <LayersMenu
      available={new Set(available)}
      {...toggles}
      nearbyRadiusKm={10}
      drawsActiveFront={drawsActiveFront}
    />
  );
}

/** El del mapa de B: lo abre el carril (`open`), y el mapa pinta el frente activo. */
function MapMenu({ available }: { available: LayerToggle[] }) {
  const toggles = useLayerToggles(MAP_INITIAL);
  const [open, setOpen] = useState(true);
  const trigger = useRef<HTMLButtonElement>(null);
  return (
    <>
      <button ref={trigger} type="button" aria-label="Capas del carril" onClick={() => setOpen(!open)} />
      <LayersMenu
        available={new Set(available)}
        {...toggles}
        nearbyRadiusKm={10}
        drawsActiveFront
        open={open}
        onOpenChange={setOpen}
        trigger={trigger}
      />
    </>
  );
}

const show = (available = EVERYTHING) =>
  act(() => root.render(<Menu available={available} />));
const button = () =>
  page.querySelector<HTMLButtonElement>("button[aria-controls]")!;
const panel = () =>
  page.querySelector<HTMLElement>(`#${button().getAttribute("aria-controls")}`);
const open = () => act(() => button().click());
/** Las casillas del desplegable, por grupo: su texto y si están marcadas. */
function groups() {
  return [...panel()!.querySelectorAll<HTMLElement>('[role="group"]')].map(
    (group) => ({
      title: group.getAttribute("aria-label"),
      items: [...group.querySelectorAll("label")].map((label) => {
        const box = label.querySelector<HTMLInputElement>(
          'input[type="checkbox"]',
        );
        return box
          ? `${box.checked ? "☑" : "☐"} ${label.textContent}`
          : label.textContent;
      }),
    }),
  );
}
const checkbox = (text: string) =>
  [...page.querySelectorAll("label")]
    .find((l) => l.textContent?.startsWith(text))!
    .querySelector("input")!;

describe("el desplegable «Capas»", () => {
  it("está cerrado al abrir el mapa y «Capas ▾» lo abre", () => {
    show();
    expect(button().textContent).toBe("Capas ▾");
    expect(panel()).toBeNull();
    open();
    expect(button().getAttribute("aria-expanded")).toBe("true");
    expect(panel()).not.toBeNull();
  });

  it("agrupado como la variante B de la maqueta: lo encendido al abrir, con la nota de cada capa y sin Copernicus EMS", () => {
    act(() =>
      root.render(<MapMenu available={[...EVERYTHING, "roads", "windGround", "windAloft"]} />),
    );
    const dialog = page.querySelector<HTMLElement>('[role="dialog"]')!;
    expect(dialog.getAttribute("aria-label")).toBe("Capas");
    const panel = () => page.querySelector<HTMLElement>('[role="dialog"]');
    const groups = () =>
      [...panel()!.querySelectorAll<HTMLElement>('[role="group"]')].map((group) => ({
        title: group.getAttribute("aria-label"),
        items: [...group.querySelectorAll("label")].map((label) => {
          const box = label.querySelector<HTMLInputElement>('input[type="checkbox"]');
          return box ? `${box.checked ? "☑" : "☐"} ${label.textContent}` : label.textContent;
        }),
      }));
    expect(groups()).toEqual([
      {
        title: "Situación",
        items: [
          "☑ Perímetro del incendio",
          "☑ Área quemada",
          "☑ Frente activo y fuego",
          "☑ Humo",
          "Intensidad del humo",
          "☑ Núcleos cercanos≤ 10 km",
          "☑ Carreteras afectadas",
          "☐ Área nueva desde la escena anterior",
        ],
      },
      {
        title: "Contexto",
        items: [
          "☑ Aguade la imagen",
          "☐ CiudadOpenStreetMap",
          "☑ Viento a 10 mempuja el fuego",
          "☐ Viento a ~1.500 mlleva el humo",
        ],
      },
      {
        title: "Referencia",
        items: ["☐ Anillos de distancia2 · 5 · 10 km", "☑ Cuadrícula0,1°", "☐ Niveles de confianza"],
      },
    ]);
    expect(page.textContent).not.toContain("Copernicus");
    // La intensidad del humo, dentro; la opacidad del relleno, en los deslizadores que le pone el mapa.
    expect(
      page.querySelector<HTMLInputElement>(
        'input[aria-label="Intensidad del humo"]',
      )!.value,
    ).toBe("1");
    // ✕ lo cierra.
    act(() => page.querySelector<HTMLButtonElement>('button[aria-label="Cerrar las capas"]')!.click());
    expect(panel()).toBeNull();
  });

  it("lo que no aplica al análisis no sale: sin la línea del perímetro (un análisis anterior a ella), el área quemada a secas", () => {
    show(["burned", "fire", "levels"]);
    open();
    expect(groups().map((g) => g.items)).toEqual([
      ["☑ Área quemada", "☑ Fuego activo"],
      ["☐ Niveles de confianza"],
    ]);
  });

  it("con su botón (el visor), los textos del de B: la nota de cada capa y, si la vista pinta el frente activo, «Frente activo y fuego»", () => {
    show(["firePerimeter", "burned", "saved", "fire", "water"]);
    open();
    expect(groups().map((g) => g.items)).toEqual([
      ["☑ Perímetro del incendio", "☑ Área quemada", "☐ Zonas que se salvarondentro del perímetro", "☑ Fuego activo"],
      ["☑ Aguade la imagen"],
    ]);
    act(() => root.render(<Menu available={["fire"]} drawsActiveFront />));
    expect(groups().map((g) => g.items)).toEqual([["☑ Frente activo y fuego"]]);
  });


  it("se cierra al pulsar fuera, no al pulsar dentro; y con Escape", () => {
    show();
    open();
    act(() => checkbox("Humo").click());
    expect(panel()).not.toBeNull();
    expect(checkbox("Humo").checked).toBe(false);
    act(() =>
      document.body.dispatchEvent(
        new MouseEvent("pointerdown", { bubbles: true }),
      ),
    );
    expect(panel()).toBeNull();
    open();
    act(() =>
      document.dispatchEvent(
        new KeyboardEvent("keydown", { key: "Escape", bubbles: true }),
      ),
    );
    expect(panel()).toBeNull();
  });
});

/** Una capa del fixture con sus contornos también en lon/lat (los mismos números). */
function lonLatLayer(kind: Layer["kind"], levels: Level[]): Layer {
  const layer = makeLayer(kind, levels);
  const contours: Contours = {
    ...layer.contours!,
    lonlat: layer.contours!.pixel,
  };
  return { ...layer, contours };
}

describe("Capas, abierto desde el carril", () => {
  const dialog = () => page.querySelector('[role="dialog"][aria-label="Capas"]');
  const press = (target: Element) =>
    act(() => target.dispatchEvent(new MouseEvent("pointerdown", { bubbles: true })));

  it("se cierra con Escape y al pulsar fuera; pulsar dentro o su botón del carril, no lo cierra", () => {
    act(() => root.render(<MapMenu available={EVERYTHING} />));
    press(dialog()!.querySelector("label")!);
    expect(dialog()).not.toBeNull();
    press(page.querySelector('button[aria-label="Capas del carril"]')!);
    expect(dialog()).not.toBeNull();
    act(() => document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true })));
    expect(dialog()).toBeNull();
    act(() => page.querySelector<HTMLButtonElement>('button[aria-label="Capas del carril"]')!.click());
    expect(dialog()).not.toBeNull();
    press(document.body);
    expect(dialog()).toBeNull();
  });
});

describe("lo que aplica a un análisis", () => {
  it("las capas que trae en lon/lat, con los niveles, y ocultar el nivel bajo si el fuego lo tiene", () => {
    const analysis = makeAnalysis([
      lonLatLayer("burned_area", ["high", "nominal"]),
      lonLatLayer("active_fire", ["high", "low"]),
      lonLatLayer("smoke", ["nominal"]),
    ]);
    expect([...availableLayers(analysis, false)]).toEqual([
      "burned",
      "fire",
      "smoke",
      "rings",
      "levels",
      "hideLow",
    ]);
    // Sin nivel bajo, no hay nada que ocultar; con los trozos sueltos del área quemada, sí.
    const noLow = {
      ...analysis,
      layers: [lonLatLayer("active_fire", ["high"])],
    };
    expect([...availableLayers(noLow, false)]).toEqual(["fire", "rings", "levels"]);
    const loose = {
      ...analysis,
      layers: [lonLatLayer("burned_area", ["high", "low"])],
    };
    expect([...availableLayers(loose, false)]).toEqual([
      "burned",
      "levels",
      "hideLow",
    ]);
  });

  it("una capa sin contornos en lon/lat o que no aplica no sale; los núcleos, si los hay; Copernicus EMS, nunca", () => {
    const nearby: Analysis["nearby"] = {
      radius_m: 10000,
      attribution: "IGN",
      settlements: [],
    };
    const analysis: Analysis = {
      ...makeAnalysis([
        makeLayer("burned_area", ["high"]),
        lonLatLayer("smoke", ["nominal"]),
      ]),
      nearby: {
        ...nearby,
        settlements: [
          {
            name: "Pinosa",
            lonlat: [-4, 40],
            distance: { value: 1, unit: "m", range: null, bound: null },
            bearing_deg: 0,
            front_lonlat: [-4, 40],
            population: 0,
            population_year: 2024,
            in_burned_area: false,
          },
        ],
      },
    };
    expect([...availableLayers(analysis, true)]).toEqual(["smoke", "nearby"]);
    expect([...availableLayers({ ...analysis, nearby }, false)]).toEqual([
      "smoke",
    ]);
    // En los píxeles del visor: todas las capas del análisis, sin lo que va en lon/lat, en el mapa.
    expect([...availableLayers(analysis, true, "pixel")]).toEqual([
      "burned",
      "smoke",
      "levels",
    ]);
  });

  it("las capas de contexto, si el análisis las trae en lon/lat: sin situar, o en un análisis guardado, no salen", () => {
    const placed: Analysis = {
      ...makeAnalysis([lonLatLayer("smoke", ["nominal"])]),
      context_layers: [makeContextLayer("urban"), makeContextLayer("water")],
    };
    expect([...availableLayers(placed, false)]).toEqual([
      "smoke",
      "water",
      "urban",
    ]);
    // Sin situar en el mapa, el agua solo tiene sus polígonos en píxeles: sale en el Visor, no aquí.
    const unplaced = {
      ...placed,
      context_layers: [makeContextLayer("water", { lonlat: false })],
    };
    expect([...availableLayers(unplaced, false)]).toEqual(["smoke"]);
    const saved: Analysis = { ...placed };
    delete saved.context_layers;
    expect([...availableLayers(saved, false)]).toEqual(["smoke"]);
  });
});
