import type { ReactNode } from "react";

import type { Analysis } from "@/api/types";
import { SmokeIcon } from "@/icons/SmokeIcon";
import { formatDay } from "@/measures/format";
import { dayText } from "@/shell/steps";
import { over } from "@/viewer/colorVision";
import { CONTEXT_KINDS, CONTEXT_LABEL } from "@/viewer/context";
import {
  BURNED_AREA_FILL,
  DATA_COLOR,
  DATA_FILL,
  MAP_SMOKE_ALPHA,
  type Rgb,
  SAVED_ZONES_FILL,
} from "@/viewer/styles";
import { ContextSwatch, LayerSwatch, Swatch } from "@/viewer/Swatch";

import { BACKGROUNDS } from "./backgrounds";
import type { Background } from "./basemap";
import {
  INITIAL_OPACITY,
  type LayerToggle,
  type LayerToggles,
  okLayer,
} from "./mapControls";
import type { Threshold } from "./Sliders";
import { type MapStep, modelHours } from "./stepView";

const rgb = (color: Rgb) => `rgb(${color.join(", ")})`;

interface LineMarkProps {
  color: Rgb;
  /** En px. */
  width: number;
  style?: "solid" | "dashed" | "dotted";
}

/** Una línea de muestra, como la pinta el mapa: su color, su grosor y su trazo. */
function LineMark({ color, width, style = "solid" }: LineMarkProps) {
  return (
    <span
      aria-hidden
      className="map-line-mark"
      style={{ borderTop: `${width}px ${style} ${rgb(color)}` }}
    />
  );
}

/** La muestra de cada capa en «Capas» y en la leyenda: su trazo o su trama, como en el mapa. */
export function LayerMark({
  layer,
  smokeStrength = 1,
}: {
  layer: LayerToggle;
  smokeStrength?: number;
}) {
  switch (layer) {
    case "firePerimeter":
      return <LineMark color={DATA_COLOR.burned_area} width={3} />;
    case "burned":
      return (
        <Swatch
          color={BURNED_AREA_FILL.color}
          fill="solid"
          fillAlpha={BURNED_AREA_FILL.alpha.high}
          line="solid"
          lineWidth={1}
          title="Área quemada"
        />
      );
    case "saved":
      return (
        <Swatch
          color={SAVED_ZONES_FILL.color}
          fill="solid"
          fillAlpha={SAVED_ZONES_FILL.alpha}
          line="none"
          title="Zonas que se salvaron"
        />
      );
    case "fire":
      return (
        <Swatch
          color={DATA_COLOR.active_fire}
          fill="solid"
          line="solid"
          lineWidth={1.5}
          title="Fuego activo"
        />
      );
    case "nearby":
      return <i aria-hidden className="map-diamond-mark" />;
    case "roads":
      return <i aria-hidden className="map-road-mark" />;
    case "windGround":
      return <i aria-hidden className="map-wind-mark" />;
    case "windAloft":
      return <i aria-hidden className="map-wind-mark aloft" />;
    case "smoke":
      return (
        <Swatch
          color={DATA_COLOR.smoke}
          fill="hatch"
          fillAlpha={Math.round(MAP_SMOKE_ALPHA * smokeStrength)}
          hatch="smoke"
          line="none"
          title="Humo"
        />
      );
    case "newArea":
      return (
        <Swatch
          color={DATA_COLOR.new_burned_area}
          fill="solid"
          fillAlpha={DATA_FILL.new_burned_area.alpha}
          line="solid"
          lineWidth={1.5}
          title="Área nueva"
        />
      );
    case "water":
    case "urban":
      return <ContextSwatch kind={layer} />;
    case "rings":
      return <i aria-hidden className="map-rings-mark" />;
    case "grid":
      return <i aria-hidden className="map-grid-mark" />;
    case "levels":
      return (
        <LineMark color={DATA_COLOR.burned_area} width={2} style="dashed" />
      );
    case "hideLow":
      return null;
  }
}

/** Los trozos sueltos del área quemada (nivel bajo): solo su línea punteada, sin relleno, como en el
 *  mapa. */
function LoosePiecesMark() {
  return <LineMark color={DATA_COLOR.burned_area} width={2} style="dotted" />;
}

/** El color que más ocupa la ortofoto PNOA de la zona (`scripts/colores_de_fondo.py`): la muestra de cada tono del área
 *  quemada va pintada encima, como se ve en el mapa. */
const ORTHOPHOTO: Rgb = [89, 88, 75];

/** Los dos tonos del área quemada, probable y posible, con la opacidad de los rellenos, sobre la ortofoto. */
function TonesMark({
  opacity,
  onlyHigh,
}: {
  opacity: number;
  onlyHigh: boolean;
}) {
  const tone = (alpha: number) =>
    rgb(over(BURNED_AREA_FILL.color, alpha * opacity, ORTHOPHOTO));
  return (
    <span aria-hidden className="map-tones-mark">
      <i
        style={{ background: tone(BURNED_AREA_FILL.alpha.high) }}
        title="probable"
      />
      {!onlyHigh && (
        <i
          style={{ background: tone(BURNED_AREA_FILL.alpha.nominal) }}
          title="posible"
        />
      )}
    </span>
  );
}

/** Una línea de la leyenda: su muestra y su texto. */
interface LegendItem {
  key: string;
  mark: ReactNode;
  text: ReactNode;
}

interface LegendProps {
  analysis: Analysis;
  /** Lo que aplica al análisis en la vista (`availableLayers`): con el perímetro del incendio, que tiene su línea. */
  available: ReadonlySet<LayerToggle>;
  /** Lo encendido en «Capas». */
  shown: LayerToggles;
  /** El fondo puesto, o ninguno; al comparar, el de cada lado de la cortina. */
  background: Background | readonly [Background, Background] | null;
  /** La opacidad de los rellenos. */
  opacity?: number;
  /** La intensidad de la trama del humo, de 0 a 1. */
  smokeStrength?: number;
  /** El umbral de confianza: lo que no lo pasa no sale. */
  threshold?: Threshold;
  /** El paso de la línea de tiempo: en un día anterior, lo de su día; en lo modelado, además, las bandas de
   *  llegada y los núcleos alcanzados. Sin ella, la imagen. */
  step?: MapStep;
  /** Lo que mide el frente activo, en km; null mientras se calcula o sin él. Es un mínimo, como el perímetro: un borde
   *  natural sale más largo cuanto más fino se mide (el glosario, «Cota»). */
  frontKm?: number | null;
  /** La hora del viento del paso, en UTC (HH:MM). */
  windUtc?: string | null;
  /** Si algún núcleo cercano está bajo el humo de la imagen. */
  smokeSettlements?: boolean;
  /** La fecha de la imagen (AAAA-MM-DD): en un día anterior, lo que es suyo lo dice. */
  imageDate?: string | null;
  /** En un día anterior, el fondo es la True Color de ese día. */
  dayBackground?: boolean;
  /** Lo que va detrás de cada viento: el del cursor (`CursorWind` de MapView). */
  cursorWind?: Partial<Record<"ground" | "aloft", ReactNode>>;
}

const oneDecimal = new Intl.NumberFormat("es-ES", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});

/** Los dieciséis rumbos, desde el norte y en sentido horario. */
const COMPASS_16 = [
  "N",
  "NNE",
  "NE",
  "ENE",
  "E",
  "ESE",
  "SE",
  "SSE",
  "S",
  "SSO",
  "SO",
  "OSO",
  "O",
  "ONO",
  "NO",
  "NNO",
] as const;

/** El rumbo en uno de los dieciséis puntos: "SSE" para 157°. */
function compass16(degrees: number): string {
  return COMPASS_16[Math.round((((degrees % 360) + 360) % 360) / 22.5) % 16] ?? "N";
}

/** Qué es el fondo: el que hay, con su nota, o los dos de la cortina, como en la maqueta. */
function backgroundText(
  background: Background | readonly [Background, Background],
): string {
  if (typeof background === "string")
    return `Fondo: ${BACKGROUNDS[background].long}, ${BACKGROUNDS[background].note}`;
  const [left, right] = background;
  return `Fondo: ${BACKGROUNDS[left].name} | ${BACKGROUNDS[right].name}`;
}

/** La leyenda: solo lo encendido, cada capa con su trazo o su trama y los colores de los datos (`viewer/styles.ts`), y
 *  la dirección del humo. Los mismos textos en el mapa y en el visor. En el mapa va centrada en el bloque de
 *  abajo (`map.css`); en el visor, abajo a la izquierda. Los dos le pasan el fondo (`background`) solo al
 *  comparar: el de cada lado de la cortina. */
export function Legend({
  analysis,
  available,
  shown,
  background,
  opacity = INITIAL_OPACITY,
  smokeStrength = 1,
  threshold = "low",
  step = { kind: "image" },
  frontKm = null,
  windUtc = null,
  smokeSettlements = false,
  imageDate = null,
  dayBackground = false,
  cursorWind = {},
}: LegendProps) {
  const on = (layer: LayerToggle) => shown[layer] && available.has(layer);
  const item = (key: string, mark: ReactNode, text: ReactNode): LegendItem => ({
    key,
    mark,
    text,
  });
  const wind = [
    on("windGround") &&
      windUtc &&
      item(
        "wind-ground",
        <LayerMark layer="windGround" />,
        <>
          Viento a 10 m · {windUtc} UTC{cursorWind.ground}
        </>,
      ),
    on("windAloft") &&
      item(
        "wind-aloft",
        <LayerMark layer="windAloft" />,
        <>
          Viento a ~1.500 m{cursorWind.aloft}
        </>,
      ),
  ];
  if (step.kind === "day") {
    // Un día anterior (la maqueta del cliente final): lo de su día y, de referencia, lo del par.
    const day = dayText(step.day);
    const image = imageDate ? dayText(imageDate) : "par";
    const dayItems = [
      (on("burned") || on("firePerimeter")) &&
        item("day-burned", <TonesMark opacity={opacity} onlyHigh={false} />, `Área quemada · ${day}`),
      on("fire") && item("day-front", <i aria-hidden className="map-front-mark" />, "Frente activo"),
      on("fire") && item("day-fire", <LayerMark layer="fire" />, "Fuego activo"),
      on("smoke") && item("day-smoke", <LayerMark layer="smoke" smokeStrength={smokeStrength} />, "Humo"),
      on("firePerimeter") &&
        item(
          "reference",
          <LineMark color={DATA_COLOR.burned_area} width={2} style="dashed" />,
          `Perímetro del ${image}`,
        ),
      on("roads") &&
        item("roads", <i aria-hidden className="map-road-mark dim" />, `Carreteras afectadas el ${image}`),
      on("nearby") && item("nearby", <LayerMark layer="nearby" />, "Núcleos"),
      ...CONTEXT_KINDS.map((kind) => on(kind) && item(kind, <LayerMark layer={kind} />, CONTEXT_LABEL[kind].name)),
      ...wind,
    ].filter((entry): entry is LegendItem => Boolean(entry));
    return (
      <ul aria-label="Leyenda" className="map-legend chamfer">
        {dayItems.map(({ key, mark, text }) => (
          <li key={key}>
            {mark}
            {text}
          </li>
        ))}
        {dayBackground ? (
          <li className="map-legend-note">Fondo: Sentinel-2 del {day}, True Color</li>
        ) : (
          background && <li className="map-legend-note">{backgroundText(background)}</li>
        )}
      </ul>
    );
  }
  const burned = on("burned");
  const burnedLayer = okLayer(analysis, "burned_area");
  const burnedZones = burnedLayer?.contours?.pixel.features ?? [];
  const loosePieces =
    burnedZones.some((f) => f.properties.level === "low") &&
    threshold === "low" &&
    !on("hideLow");
  const direction = analysis.smoke_direction;
  const newArea = analysis.new_burned_area;
  const hours = modelHours(step);
  const items = [
    step.kind === "model" &&
      item(
        "bands",
        <i aria-hidden className="map-bands-mark" />,
        `Llegada en 0–3 · 3–6 · 6–12 · 12–24 h (hasta +${hours} h) · modelado`,
      ),
    step.kind === "model" &&
      on("nearby") &&
      item("reached", <i aria-hidden className="map-reached-mark" />, "Núcleo alcanzado"),
    on("firePerimeter") &&
      item(
        "fire-perimeter",
        <LayerMark layer="firePerimeter" />,
        "Perímetro del incendio",
      ),
    burned &&
      item(
        "burned",
        <TonesMark opacity={opacity} onlyHigh={threshold === "high"} />,
        threshold === "high"
          ? "Área quemada · probable"
          : "Área quemada · probable | posible",
      ),
    on("saved") &&
      item("saved", <LayerMark layer="saved" />, "Zonas que se salvaron"),
    burned &&
      loosePieces &&
      item("loose-pieces", <LoosePiecesMark />, "Trozos sueltos · nivel bajo"),
    burned &&
      on("levels") &&
      item("levels", <LayerMark layer="levels" />, "Borde del nivel probable"),
    on("newArea") &&
      newArea &&
      item(
        "newArea",
        <LayerMark layer="newArea" />,
        `Área nueva desde el ${formatDay(newArea.previous_scene.acquisition_date.value)}`,
      ),
    on("fire") &&
      frontKm !== null &&
      item("front", <i aria-hidden className="map-front-mark" />, `Frente activo · ≥ ${oneDecimal.format(frontKm)} km`),
    on("fire") &&
      item(
        "fire",
        on("levels") ? (
          <LayerSwatch kind="active_fire" />
        ) : (
          <LayerMark layer="fire" />
        ),
        "Fuego activo",
      ),
    ...wind,
    on("smoke") &&
      item(
        "smoke",
        <LayerMark layer="smoke" smokeStrength={smokeStrength} />,
        direction ? `Humo · hacia ${compass16(direction.toward_deg)}` : "Humo",
      ),
    on("nearby") &&
      item("nearby", <LayerMark layer="nearby" />, "Núcleos cercanos"),
    on("nearby") && smokeSettlements && item("smoke-settlement", <SmokeIcon />, "Núcleo bajo el humo"),
    on("roads") && item("roads", <i aria-hidden className="map-road-mark dashed" />, "Carretera cortada · área quemada"),
    on("roads") &&
      item("roads-risk", <i aria-hidden className="map-road-mark" />, "en riesgo · junto al fuego activo"),
    on("roads") && item("roads-course", <i aria-hidden className="map-road-mark course" />, "su recorrido"),
    on("rings") &&
      item(
        "rings",
        <LayerMark layer="rings" />,
        "2 · 5 · 10 km del fuego activo",
      ),
    ...CONTEXT_KINDS.map(
      (kind) =>
        on(kind) &&
        item(
          kind,
          <LayerMark layer={kind} />,
          `${CONTEXT_LABEL[kind].name} · ${CONTEXT_LABEL[kind].legend}`,
        ),
    ),
  ].filter((entry): entry is LegendItem => Boolean(entry));
  return (
    <ul aria-label="Leyenda" className="map-legend chamfer">
      {items.map(({ key, mark, text }) => (
        <li key={key}>
          {mark}
          {text}
        </li>
      ))}
      {background && <li className="map-legend-note">{backgroundText(background)}</li>}
    </ul>
  );
}
