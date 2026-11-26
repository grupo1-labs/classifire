// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type {
  Analysis,
  FirePerimeter,
  Layer,
  Measure,
  NewBurnedArea,
} from "@/api/types";
import { makeAnalysis, makeLayer } from "@/viewer/fixtures";

import type { Background } from "./basemap";
import { LayersMenu } from "./LayersMenu";
import { availableLayers, type LayerToggle, MAP_INITIAL, useLayerToggles } from "./mapControls";
import { Legend } from "./Legend";
import { Sliders, useThreshold } from "./Sliders";
import type { MapStep } from "./stepView";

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

const ha: Measure = { value: 1, unit: "ha", range: null, bound: null };
/** Una capa con sus contornos también en lon/lat, como la de un análisis situado. */
const lonLat = (layer: Layer): Layer => ({
  ...layer,
  contours: { ...layer.contours!, lonlat: layer.contours!.pixel },
});
const perimeter: FirePerimeter = {
  pixel: { type: "MultiPolygon", coordinates: [] },
  lonlat: { type: "MultiPolygon", coordinates: [] },
  length: { ...ha, unit: "m" },
  parts: 1,
  outside: ha,
  method: "prueba",
};
const newArea: NewBurnedArea = {
  previous_scene: {
    name: "prueba/2026-07-23_S2A",
    acquisition_date: { value: "2026-07-23", source: "file" },
  },
  method: "prueba",
  contours: {
    pixel: { type: "FeatureCollection", features: [] },
    lonlat: null,
  },
  measures: {
    area: ha,
    perimeter: { ...ha, unit: "m" },
    by_level: [],
    component_count: 0,
    components: [],
  },
  unseen: {
    contours: {
      pixel: { type: "FeatureCollection", features: [] },
      lonlat: null,
    },
    area: ha,
    no_data_area: ha,
    cloud_area: ha,
  },
  direction: null,
};
/** Ávila-Madrid en pequeño: lo quemado con su perímetro del incendio, el fuego, el humo con su dirección y un área
 *  nueva. */
const avila: Analysis = {
  ...makeAnalysis([
    {
      ...lonLat(makeLayer("burned_area", ["high", "nominal"])),
      fire_perimeter: perimeter,
    },
    makeLayer("active_fire", ["high", "low"]),
    makeLayer("smoke", ["nominal"]),
  ]),
  smoke_direction: {
    toward_deg: 160.2,
    uncertainty_deg: 74.3,
    reference: "image",
    plumes: [],
  },
  new_burned_area: newArea,
};
const EVERYTHING = new Set<LayerToggle>([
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
]);

/** Las capas y la leyenda, con el mismo estado, como en el mapa; `available`, lo que aplica (todo, si no se dice). */
function MapCorner({
  analysis,
  background,
  available = EVERYTHING,
}: {
  analysis: Analysis;
  background: Background | null;
  available?: ReadonlySet<LayerToggle>;
}) {
  const toggles = useLayerToggles(MAP_INITIAL);
  const threshold = useThreshold();
  return (
    <>
      <LayersMenu available={available} {...toggles} />
      <Sliders {...toggles} {...threshold} levels={toggles.shown.levels} />
      <Legend
        analysis={analysis}
        available={available}
        shown={toggles.shown}
        background={background}
        threshold={toggles.shown.levels ? threshold.threshold : "low"}
      />
    </>
  );
}

const show = (analysis = avila, background: Background | null = "orthophoto") =>
  act(() =>
    root.render(<MapCorner analysis={analysis} background={background} />),
  );
const items = () =>
  [...page.querySelectorAll('[aria-label="Leyenda"] li')].map(
    (li) => li.textContent,
  );
/** Marca o desmarca una casilla de «Capas», abriéndolo si hace falta. */
function click(text: string) {
  const capas = page.querySelector<HTMLButtonElement>("button[aria-controls]")!;
  if (capas.getAttribute("aria-expanded") !== "true") act(() => capas.click());
  const label = [...page.querySelectorAll("label")].find((l) =>
    l.textContent?.startsWith(text),
  )!;
  act(() => label.querySelector("input")!.click());
}

describe("la leyenda del mapa", () => {
  it("enseña solo lo encendido (al abrir, la variante B), con la dirección del humo y qué es el fondo", () => {
    show();
    expect(items()).toEqual([
      "Perímetro del incendio",
      "Área quemada · probable | posible",
      "Fuego activo",
      "Humo · hacia SSE",
      "Núcleos cercanos",
      "Agua · no se marca como quemada",
      "Fondo: Ortofoto PNOA (IGN), para orientarse; otro sensor y otra fecha",
    ]);
  });

  it("cambia con las capas: sin humo ni agua, con los niveles, el área nueva y los anillos; sin Copernicus EMS", () => {
    show();
    click("Humo");
    click("Agua");
    click("Niveles de confianza");
    click("Área nueva");
    click("Anillos de distancia");
    expect(items()).toEqual([
      "Perímetro del incendio",
      "Área quemada · probable | posible",
      "Borde del nivel probable",
      "Área nueva desde el 23 jul",
      "Fuego activo",
      "Núcleos cercanos",
      "2 · 5 · 10 km del fuego activo",
      "Fondo: Ortofoto PNOA (IGN), para orientarse; otro sensor y otra fecha",
    ]);
    click("Área quemada");
    expect(items()).not.toContain("Borde del nivel probable");
    expect(items()).toContain("Perímetro del incendio");
    click("Perímetro del incendio");
    expect(items()).not.toContain("Perímetro del incendio");
  });

  it("con los niveles, el fuego enseña el trazo de cada uno; sin ellos, uno solo", () => {
    show();
    const fireMarks = () =>
      [...page.querySelectorAll('[aria-label="Leyenda"] li')]
        .find((li) => li.textContent === "Fuego activo")!
        .querySelectorAll("[data-swatch-mark]").length;
    expect(fireMarks()).toBe(1);
    click("Niveles de confianza");
    expect(fireMarks()).toBe(3);
  });

  it("los trozos sueltos del área quemada (nivel bajo), con su línea punteada, salvo con el umbral más alto", () => {
    const loose: Analysis = {
      ...avila,
      layers: [
        {
          ...lonLat(makeLayer("burned_area", ["high", "low"])),
          fire_perimeter: perimeter,
        },
      ],
    };
    show(loose);
    const step = (text: string) =>
      act(() =>
        [...page.querySelectorAll<HTMLButtonElement>("button[aria-pressed]")]
          .find((b) => b.textContent === text)!
          .click(),
      );
    expect(items()).toContain("Trozos sueltos · nivel bajo");
    click("Niveles de confianza");
    step("Probable + posible");
    expect(items()).not.toContain("Trozos sueltos · nivel bajo");
    expect(items()).toContain("Área quemada · probable | posible");
    step("Solo probable");
    expect(items()).toContain("Área quemada · probable");
    // Sin «Niveles de confianza», el umbral no se ve y se ve todo.
    click("Niveles de confianza");
    expect(
      page.querySelector('input[aria-label="Umbral de confianza"]'),
    ).toBeNull();
    expect(items()).toContain("Trozos sueltos · nivel bajo");
    click("Niveles de confianza");
    step("Todo");
    expect(items()).toContain("Trozos sueltos · nivel bajo");
  });

  it("las capas de contexto: el agua, encendida al abrir, y la ciudad, cada una con la muestra de su trama", () => {
    show();
    expect(items()).toContain("Agua · no se marca como quemada");
    click("Ciudad");
    expect(items()).toEqual([
      "Perímetro del incendio",
      "Área quemada · probable | posible",
      "Fuego activo",
      "Humo · hacia SSE",
      "Núcleos cercanos",
      "Agua · no se marca como quemada",
      "Ciudad · © colaboradores de OpenStreetMap",
      "Fondo: Ortofoto PNOA (IGN), para orientarse; otro sensor y otra fecha",
    ]);
    const mark = (text: string) =>
      [...page.querySelectorAll('[aria-label="Leyenda"] li')]
        .find((li) => li.textContent?.startsWith(text))!
        .querySelector<HTMLElement>("[data-swatch-mark]");
    expect(mark("Agua")?.title).toBe("Agua");
    expect(mark("Ciudad")?.title).toBe("Ciudad");
    click("Agua");
    expect(items()).not.toContain("Agua · no se marca como quemada");
  });

  it("el perímetro del incendio, solo si aplica: con su línea en el espacio de la vista (`availableLayers`)", () => {
    const withoutLine: Analysis = {
      ...avila,
      layers: [{ ...lonLat(makeLayer("burned_area", ["high"])), fire_perimeter: { ...perimeter, lonlat: null } }],
    };
    const legend = (analysis: Analysis, space: "lonlat" | "pixel") =>
      act(() =>
        root.render(
          <Legend
            analysis={analysis}
            available={availableLayers(analysis, false, space)}
            shown={MAP_INITIAL}
            background={null}
          />,
        ),
      );
    legend(withoutLine, "lonlat");
    expect(items()).not.toContain("Perímetro del incendio");
    // En los píxeles del visor sí la tiene.
    legend(withoutLine, "pixel");
    expect(items()).toContain("Perímetro del incendio");
  });

  it("sin perímetro del incendio ni dirección del humo, el área quemada y el humo a secas; y otro fondo", () => {
    const plain: Analysis = {
      ...avila,
      layers: [
        makeLayer("burned_area", ["high"]),
        makeLayer("active_fire", ["high"]),
        makeLayer("smoke", ["nominal"]),
      ],
      smoke_direction: null,
    };
    // Sin la línea del perímetro, `availableLayers` no da su capa.
    const available = new Set([...EVERYTHING].filter((layer) => layer !== "firePerimeter"));
    act(() => root.render(<MapCorner analysis={plain} background="smoke_free" available={available} />));
    expect(items()).toEqual([
      "Área quemada · probable | posible",
      "Fuego activo",
      "Humo",
      "Núcleos cercanos",
      "Agua · no se marca como quemada",
      "Fondo: Sentinel-2 sin humo, reconstruida desde el SWIR: no es una foto",
    ]);
  });
});

describe("la leyenda de cada paso de la línea de tiempo", () => {
  const WITH_LAYERS = new Set<LayerToggle>([...EVERYTHING, "roads", "windGround", "windAloft"]);
  const showStep = (step: MapStep, dayBackground = false) =>
    act(() =>
      root.render(
        <Legend
          analysis={avila}
          available={WITH_LAYERS}
          shown={MAP_INITIAL}
          background={null}
          step={step}
          frontKm={39.96}
          windUtc={step.kind === "day" ? "11:00" : "11:15"}
          smokeSettlements
          imageDate="2026-07-26"
          dayBackground={dayBackground}
        />,
      ),
    );

  it("en la imagen: el frente activo con sus km, el viento con su hora, los núcleos bajo el humo y las carreteras", () => {
    showStep({ kind: "image" });
    expect(items()).toEqual([
      "Perímetro del incendio",
      "Área quemada · probable | posible",
      "Frente activo · ≥ 40,0 km",
      "Fuego activo",
      "Viento a 10 m · 11:15 UTC",
      "Humo · hacia SSE",
      "Núcleos cercanos",
      "Núcleo bajo el humo",
      "Carretera cortada · área quemada",
      "en riesgo · junto al fuego activo",
      "su recorrido",
      "Agua · no se marca como quemada",
    ]);
    // Lo cortado, a trozos, como la vía interrumpida; lo que está en riesgo, continuo; el recorrido, gris y fino
    expect([...page.querySelectorAll(".map-road-mark")].map((mark) => mark.className)).toEqual([
      "map-road-mark dashed",
      "map-road-mark",
      "map-road-mark course",
    ]);
  });

  it("en lo modelado, delante, las bandas de llegada hasta su hora y los núcleos alcanzados", () => {
    showStep({ kind: "model", hours: 6 });
    expect(items().slice(0, 3)).toEqual([
      "Llegada en 0–3 · 3–6 · 6–12 · 12–24 h (hasta +6 h) · modelado",
      "Núcleo alcanzado",
      "Perímetro del incendio",
    ]);
  });

  it("los núcleos alcanzados, solo con «Núcleos cercanos» encendido", () => {
    act(() =>
      root.render(
        <Legend
          analysis={avila}
          available={WITH_LAYERS}
          shown={{ ...MAP_INITIAL, nearby: false }}
          background={null}
          step={{ kind: "model", hours: 6 }}
        />,
      ),
    );
    expect(items()).toContain("Llegada en 0–3 · 3–6 · 6–12 · 12–24 h (hasta +6 h) · modelado");
    expect(items()).not.toContain("Núcleo alcanzado");
  });

  it("en un día anterior, lo de su día, el perímetro y las carreteras del par de referencia, y su True Color de fondo", () => {
    showStep({ kind: "day", day: "2026-07-24" }, true);
    expect(items()).toEqual([
      "Área quemada · 24 jul",
      "Frente activo",
      "Fuego activo",
      "Humo",
      "Perímetro del 26 jul",
      "Carreteras afectadas el 26 jul",
      "Núcleos",
      "Agua",
      "Viento a 10 m · 11:00 UTC",
      "Fondo: Sentinel-2 del 24 jul, True Color",
    ]);
  });
});
