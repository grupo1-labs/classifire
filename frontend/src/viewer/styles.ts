import type { LayerKind, Level } from "@/api/types";

import type { Hatch } from "./pattern";

export type Rgb = [number, number, number];

/** Los colores de los datos. El color dice qué es (R11): uno por capa, el mismo en todos sus niveles. La prueba de
 *  daltonismo (`styles.test.ts`) mide cada par sobre fondos reales: una capa nueva pone aquí su color, y en
 *  `DATA_FILL`, su relleno. */
export const DATA_COLOR = {
  active_fire: [255, 170, 0],
  burned_area: [200, 30, 110],
  /** Gris claro: con un gris medio (170), lo quemado y el humo son el mismo gris con deuteranopía. */
  smoke: [220, 220, 220],
  /** El área nueva, en violeta: el rosa de la maqueta se confundía con lo quemado y con el humo, también con
   *  visión normal sobre los fondos claros. */
  new_burned_area: [135, 45, 255],
  /** Copernicus EMS, en cian, que no es de ninguna de nuestras capas: el color dice de quién es, y la forma, qué es. */
  ems: [0, 220, 255],
  /** Las capas de contexto, con su trama (`CONTEXT_PATTERN`). El agua, en azul pizarra: el azul vivo de antes
   *  se confundía con el violeta del área nueva con deuteranopía (ΔE 3,5), y el agua de la imagen es oscura, así que
   *  su trama tiene que ser clara. */
  water: [132, 156, 184],
  /** La ciudad, casi negra, que se ve sobre los tejados claros: con daltonismo, solo los colores muy oscuros se
   *  distinguen de todos los de arriba. */
  urban: [20, 20, 20],
} satisfies Record<string, Rgb>;

export type DataLayer = keyof typeof DATA_COLOR;

/** El color de cada capa del análisis. */
export const KIND_COLOR: Record<LayerKind, Rgb> = {
  active_fire: DATA_COLOR.active_fire,
  burned_area: DATA_COLOR.burned_area,
  smoke: DATA_COLOR.smoke,
};

/** Opacidad fija del relleno: nunca depende del nivel ni de la puntuación (R11 §7). */
export const FILL_ALPHA = 150;

/** El área quemada en el mapa, como en la maqueta v23: un relleno suave, en una imagen, con dos
 *  tonos, uno por nivel (probable y posible), debajo de la línea del perímetro del incendio. Es el color de lo quemado
 *  al 55 %, para que la línea, en su color, se lea encima. Alfa de 0 a 255, que la opacidad del relleno multiplica. La
 *  prueba de daltonismo aún no mide este relleno ni el humo del mapa (`MAP_SMOKE_ALPHA`). */
export const BURNED_AREA_FILL = {
  color: DATA_COLOR.burned_area.map((c) => Math.round(c * 0.55)) as Rgb,
  alpha: { high: 140, nominal: 78 },
};

/** Las zonas que se salvaron: lo que queda dentro del perímetro del incendio y no está en el
 *  área quemada, en verde suave. Alfa de 0 a 255: `alpha`, el del relleno del mapa, que la opacidad del relleno
 *  multiplica; `hatchAlpha`, el de la trama del visor, que la prueba de daltonismo mide con las capas de contexto. */
export const SAVED_ZONES_FILL = { color: [60, 200, 90] as Rgb, alpha: 90, hatchAlpha: 200 };

/** El humo en el mapa: solo su trama, sin línea y más transparente que los rellenos, como en la
 *  maqueta, para que no tape la ortofoto: es contexto. */
export const MAP_SMOKE_ALPHA = 90;

/** El deslizador de la intensidad de la trama del humo, en el mapa y en el visor: de casi
 *  invisible (`min`) a la de siempre (`max`, el valor al abrir). Multiplica el alfa del relleno del humo. */
export const SMOKE_STRENGTH = { min: 0.05, max: 1, step: 0.05 } as const

/** El relleno de una capa como se pinta: su opacidad (0–255; sin relleno, `null`) y, si siempre va encima de otra
 *  capa, cuál. Las líneas van opacas. */
export interface DataFill {
  alpha: number | null;
  above?: DataLayer;
}

export const DATA_FILL = {
  active_fire: { alpha: FILL_ALPHA },
  burned_area: { alpha: FILL_ALPHA },
  smoke: { alpha: FILL_ALPHA },
  new_burned_area: { alpha: FILL_ALPHA, above: "burned_area" },
  ems: { alpha: null },
  water: { alpha: 220 },
  urban: { alpha: 220 },
} satisfies Record<DataLayer, DataFill>;

export interface LevelStyle {
  fill: "solid" | "hatch" | "none";
  dashed: boolean;
}

/** La trama o el trazo dicen cuánto nos fiamos (R11 §5.1).
 *  Fuego: alto relleno, medio rayado, bajo solo contorno punteado. Quemado: probable relleno, posible rayado. */
export function levelStyle(level: Level): LevelStyle {
  switch (level) {
    case "high":
      return { fill: "solid", dashed: false };
    case "nominal":
      return { fill: "hatch", dashed: false };
    case "low":
      return { fill: "none", dashed: true };
  }
}

/** Los niveles de cada capa del análisis (R11 §5.1). El humo no tiene niveles: todo él es la zona potencialmente
 *  oculta, que se pinta como un nivel medio. */
export const KIND_LEVELS: Record<LayerKind, Level[]> = {
  active_fire: ["high", "nominal", "low"],
  burned_area: ["high", "nominal"],
  smoke: ["nominal"],
};

/** Cómo se ve una zona de una capa en un nivel, con la trama y el trazo de cada nivel (R11 §5.1): su relleno, su
 *  trama y su línea. El área quemada lleva siempre la línea de su perímetro; las demás capas, la del borde de cada
 *  zona, salvo con relleno. Lo enseña la muestra de cada capa en la leyenda, como la pinta «Niveles de confianza». */
export function zoneLook(kind: LayerKind, level: Level) {
  const { fill, dashed } = levelStyle(level);
  const line =
    kind === "burned_area"
      ? "solid"
      : fill === "solid"
        ? "none"
        : dashed
          ? "dashed"
          : "solid";
  const hatch: Hatch = kind === "smoke" ? "smoke" : "hatch";
  return { fill, hatch, line, lineWidth: dashed ? 2 : 1 } as const;
}

/** Orden de dibujo, de abajo arriba: lo quemado debajo, luego el humo y el fuego encima. */
export const DRAW_ORDER: LayerKind[] = ["burned_area", "smoke", "active_fire"];

/** Del nivel menos fiable al más fiable: el alto se dibuja encima. */
export const LEVEL_DRAW_ORDER: Level[] = ["low", "nominal", "high"];

/** El color de una capa en CSS: la muestra del tooltip y el borde de la etiqueta de un núcleo dentro de lo quemado. */
export const kindColor = (kind: LayerKind) =>
  `rgb(${KIND_COLOR[kind].join(",")})`;
