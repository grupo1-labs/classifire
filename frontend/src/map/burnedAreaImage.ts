/** La imagen del área quemada, como en la maqueta v23: un relleno suave con dos tonos, uno por nivel, en una sola
 *  imagen. La del mapa, en lon/lat: MapLibre la pone como fuente `image` y la tiende sobre el
 *  relieve sin coste por fotograma, en vez de los ~18.000 polígonos de deck.gl de Ávila-Madrid. La del visor,
 *  en los píxeles del análisis: deck.gl la pone encima de la imagen del reto.
 *
 *  La del mapa se pinta en Web Mercator, la cuadrícula del mapa, sobre la caja de la huella: la imagen es un rectángulo
 *  con los lados en meridianos y paralelos, y MapLibre la coloca exacta, como las de `map_images`. Los contornos en
 *  píxeles estirados entre las esquinas de la huella se apartarían hasta ~100 m en el centro de Ávila-Madrid: su imagen
 *  va en lon/lat (EPSG:4326), y el mapa, en Mercator.
 *
 *  Pasar los puntos a la imagen y rellenar va en un worker (`burnedAreaWorker.ts`), una vez por análisis; sin workers,
 *  aquí. Sin MapLibre ni React: el worker carga este módulo. */
import type { Analysis, Level } from "@/api/types";
import type { Space } from "@/viewer/layers";
import { BURNED_AREA_FILL, SAVED_ZONES_FILL } from "@/viewer/styles";

import { footprintBounds, type LonLatBox, toMercator } from "./mercator";

/** Una esquina de la imagen: lon y lat, o x e y en píxeles del análisis. */
type Corner = [number, number];

export interface BurnedAreaImage {
  /** Sus esquinas: arriba a la izquierda, arriba a la derecha, abajo a la derecha y abajo a la izquierda. En lon/lat,
   *  para la fuente `image` del mapa; en píxeles del análisis, para el visor. */
  coordinates: [Corner, Corner, Corner, Corner];
  width: number;
  height: number;
  /** RGBA sin premultiplicar, fila a fila desde arriba. */
  data: Uint8ClampedArray;
}

/** Cómo pasan los puntos a la imagen. En lon/lat, a Web Mercator sobre la caja de la huella (oeste, sur, este y
 *  norte); en píxeles del análisis, multiplicados por `scale`: la imagen es la del análisis, entera, a la mitad o a un
 *  cuarto. */
export type BurnedAreaFrame =
  | { space: "lonlat"; box: LonLatBox }
  | { space: "pixel"; scale: number };

/** Lo que pinta el worker, en arrays que se le pasan sin copiarlos. */
export interface BurnedAreaJob {
  width: number;
  height: number;
  frame: BurnedAreaFrame;
  /** Las dos coordenadas de cada punto de cada anillo, seguidas: lon y lat, o x e y en píxeles del análisis. */
  points: Float64Array;
  /** Dónde empieza cada anillo en `points`, contado en puntos, y uno más al final. */
  rings: Uint32Array;
  /** De abajo arriba, los anillos [from, to) de cada nivel y su color. */
  passes: {
    from: number;
    to: number;
    rgba: [number, number, number, number];
  }[];
}

/** Qué imagen se pinta. */
export interface BurnedAreaOptions {
  /** En lon/lat, para el mapa (por defecto), o en los píxeles del análisis, para el visor. */
  space?: Space;
  /** La de las zonas que se salvaron: el perímetro del incendio en verde y, encima, el área
   *  quemada transparente, que lo borra. */
  saved?: boolean;
  /** Con el umbral en «Solo probable», el relleno, solo con lo probable. */
  onlyHigh?: boolean;
}

/** Lo más que mide el lado mayor de la imagen, en px. La del reto, entera o a la mitad o a un cuarto: Ávila-Madrid (9930
 *  px de 12 m), a un cuarto, 2483 px de ~49 m. Con la línea del perímetro del incendio encima, el borde del relleno no
 *  tiene que ser fino, y la textura cabe en cualquier gráfica. En el visor, la imagen del reto que se ve mide 2048 px:
 *  el relleno no tiene menos detalle que ella. */
const MAX_SIDE = 2560;
/** Los niveles del área quemada, de abajo arriba: lo probable encima de lo posible. */
const LEVELS = ["nominal", "high"] as const satisfies Level[];

/** El trabajo de pintar la imagen del área quemada de un análisis: sus contornos en `space`, aplanados. Sin área
 *  quemada, en lon/lat sin georreferencia o sin sus contornos en lon/lat, o con `saved` sin perímetro del incendio,
 *  null. */
export function burnedAreaJob(
  analysis: Analysis,
  { space = "lonlat", saved = false, onlyHigh = false }: BurnedAreaOptions = {},
): BurnedAreaJob | null {
  const layer = analysis.layers.find(
    (l) => l.kind === "burned_area" && l.status === "ok",
  );
  const features =
    space === "pixel"
      ? layer?.contours?.pixel.features
      : layer?.contours?.lonlat?.features;
  const perimeter =
    space === "pixel"
      ? layer?.fire_perimeter?.pixel?.coordinates
      : layer?.fire_perimeter?.lonlat?.coordinates;
  const placed = features && imageFrame(analysis, space);
  if (!features || !placed || (saved && !perimeter)) return null;
  // Con el umbral en «Solo probable», el relleno, solo con lo probable.
  const drawn = LEVELS.map((level) =>
    onlyHigh && !saved && level !== "high"
      ? []
      : features.filter((f) => f.properties.level === level),
  );
  const savedRings = saved ? perimeter!.flat() : [];
  // Se cuentan antes los puntos y los anillos: así se escriben directamente en sus arrays (con Ávila-Madrid, 513.571
  // puntos en el hilo principal).
  let pointCount = 0;
  let ringCount = 0;
  for (const ring of [
    ...savedRings,
    ...drawn.flat().flatMap((f) => f.geometry.coordinates.flat()),
  ]) {
    pointCount += ring.length;
    ringCount++;
  }
  const points = new Float64Array(2 * pointCount);
  const rings = new Uint32Array(ringCount + 1);
  const passes: BurnedAreaJob["passes"] = [];
  let point = 0;
  let ringIndex = 0;
  const push = (ring: number[][]) => {
    for (const [a, b] of ring) {
      points[2 * point] = a!;
      points[2 * point + 1] = b!;
      point++;
    }
    rings[++ringIndex] = point;
  };
  if (saved) {
    savedRings.forEach(push);
    passes.push({
      from: 0,
      to: ringIndex,
      rgba: [...SAVED_ZONES_FILL.color, SAVED_ZONES_FILL.alpha],
    });
  }
  LEVELS.forEach((level, i) => {
    const from = ringIndex;
    for (const feature of drawn[i]!) {
      for (const polygon of feature.geometry.coordinates) {
        polygon.forEach(push);
      }
    }
    passes.push({
      from,
      to: ringIndex,
      rgba: saved
        ? [0, 0, 0, 0]
        : [...BURNED_AREA_FILL.color, BURNED_AREA_FILL.alpha[level]],
    });
  });
  return { ...placed, points, rings, passes };
}

/** El marco de la imagen y su tamaño: el de la imagen del reto, entera, a la mitad o a un cuarto si no cabe en
 *  `MAX_SIDE`. En lon/lat, con la forma de la caja de la huella en Mercator; sin georreferencia, null. */
function imageFrame(
  analysis: Analysis,
  space: Space,
): Pick<BurnedAreaJob, "width" | "height" | "frame"> | null {
  const { width, height } = analysis.grid;
  const longest = Math.max(width, height);
  const scale =
    longest > MAX_SIDE ? 2 ** -Math.ceil(Math.log2(longest / MAX_SIDE)) : 1;
  if (space === "pixel") {
    return {
      width: Math.ceil(width * scale),
      height: Math.ceil(height * scale),
      frame: { space, scale },
    };
  }
  const corners = analysis.georeference?.corners_lonlat;
  if (!corners) return null;
  const [[west, south], [east, north]] = footprintBounds(corners);
  const frame: BurnedAreaFrame = { space, box: [west, south, east, north] };
  const side = Math.ceil(longest * scale);
  const [x0, y0] = toMercator([west, north]);
  const [x1, y1] = toMercator([east, south]);
  const aspect = (x1 - x0) / (y1 - y0);
  return aspect >= 1
    ? { width: side, height: Math.max(1, Math.round(side / aspect)), frame }
    : { width: Math.max(1, Math.round(side * aspect)), height: side, frame };
}

/** Pinta la imagen: cada nivel, con su color, donde lo cubren sus anillos (par-impar). Un píxel es del nivel si su
 *  centro cae dentro. */
export function paintBurnedArea({
  width,
  height,
  frame,
  points,
  rings,
  passes,
}: BurnedAreaJob): Uint8ClampedArray {
  const data = new Uint8ClampedArray(width * height * 4);
  const pixels = new Uint32Array(data.buffer);
  const n = points.length / 2;
  const xs = new Float64Array(n);
  const ys = new Float64Array(n);
  if (frame.space === "pixel") {
    for (let i = 0; i < n; i++) {
      xs[i] = points[2 * i]! * frame.scale;
      ys[i] = points[2 * i + 1]! * frame.scale;
    }
  } else {
    const [west, south, east, north] = frame.box;
    const [x0, y0] = toMercator([west, north]);
    const [x1, y1] = toMercator([east, south]);
    for (let i = 0; i < n; i++) {
      const [x, y] = toMercator([points[2 * i]!, points[2 * i + 1]!]);
      xs[i] = ((x - x0) / (x1 - x0)) * width;
      ys[i] = ((y - y0) / (y1 - y0)) * height;
    }
  }
  for (const { from, to, rgba } of passes) {
    const color = new Uint32Array(Uint8ClampedArray.from(rgba).buffer)[0]!;
    fill(pixels, width, height, xs, ys, rings.subarray(from, to + 1), color);
  }
  return data;
}

/** Rellena con `color` los píxeles que cubren los anillos, por filas: en cada una, los cortes de los lados con su centro,
 *  ordenados, y de dos en dos (par-impar). Así un hueco queda vacío, y el lado que comparten dos zonas vecinas corta dos
 *  veces en el mismo punto y no las separa. `rings`: dónde empieza cada anillo en `xs` e `ys`, y uno más. */
function fill(
  pixels: Uint32Array,
  width: number,
  height: number,
  xs: Float64Array,
  ys: Float64Array,
  rings: Uint32Array,
  color: number,
) {
  // Como mucho, un lado por punto.
  const sides = rings[rings.length - 1]! - rings[0]!;
  const firstRow = new Int32Array(sides);
  const lastRow = new Int32Array(sides);
  const x = new Float64Array(sides);
  const slope = new Float64Array(sides);
  let count = 0;
  // Los lados que pasan por el centro de alguna fila: la primera y la última, y su x en el centro de la primera.
  for (let r = 0; r + 1 < rings.length; r++) {
    const start = rings[r]!;
    const end = rings[r + 1]!;
    for (let i = start; i < end; i++) {
      const j = i + 1 < end ? i + 1 : start;
      let [ax, ay, bx, by] = [xs[i]!, ys[i]!, xs[j]!, ys[j]!];
      if (ay === by) continue;
      if (ay > by) [ax, ay, bx, by] = [bx, by, ax, ay];
      const top = Math.max(0, Math.ceil(ay - 0.5));
      const bottom = Math.min(height - 1, Math.ceil(by - 0.5) - 1);
      if (top > bottom) continue;
      firstRow[count] = top;
      lastRow[count] = bottom;
      slope[count] = (bx - ax) / (by - ay);
      x[count] = ax + (top + 0.5 - ay) * slope[count]!;
      count++;
    }
  }
  // Por la fila en la que empiezan.
  const starts = new Int32Array(height + 1);
  for (let e = 0; e < count; e++) starts[firstRow[e]! + 1]!++;
  for (let row = 0; row < height; row++) starts[row + 1]! += starts[row]!;
  const next = starts.slice();
  const order = new Int32Array(count);
  for (let e = 0; e < count; e++) order[next[firstRow[e]!]!++] = e;
  // Fila a fila, con los lados que la cruzan.
  const active = new Int32Array(count);
  const cuts = new Float64Array(count);
  let crossing = 0;
  for (let row = 0; row < height; row++) {
    for (let k = starts[row]!; k < starts[row + 1]!; k++)
      active[crossing++] = order[k]!;
    if (crossing === 0) continue;
    for (let k = 0; k < crossing; k++) cuts[k] = x[active[k]!]!;
    const sorted = cuts.subarray(0, crossing).sort();
    const offset = row * width;
    for (let k = 0; k + 1 < crossing; k += 2) {
      const a = Math.max(0, Math.ceil(sorted[k]! - 0.5));
      const b = Math.min(width, Math.ceil(sorted[k + 1]! - 0.5));
      if (a < b) pixels.fill(color, offset + a, offset + b);
    }
    let kept = 0;
    for (let k = 0; k < crossing; k++) {
      const e = active[k]!;
      if (lastRow[e]! > row) {
        x[e]! += slope[e]!;
        active[kept++] = e;
      }
    }
    crossing = kept;
  }
}

/** La imagen del área quemada de un análisis, en lon/lat para el mapa o en píxeles para el visor (`options`), pintada en
 *  un worker para no parar la página; sin workers (o si el worker falla), aquí. Sin área quemada, o en lon/lat sin
 *  georreferencia o sin sus contornos en lon/lat, null. Con `signal` abortado, no se espera al worker. */
export async function loadBurnedAreaImage(
  analysis: Analysis,
  signal?: AbortSignal,
  options: BurnedAreaOptions = {},
): Promise<BurnedAreaImage | null> {
  const job = burnedAreaJob(analysis, options);
  if (!job) return null;
  const { width, height, frame } = job;
  const data = await paintAway(
    job,
    () => paintBurnedArea(burnedAreaJob(analysis, options)!),
    signal,
  );
  // En lon/lat, la caja de la huella; en píxeles, la imagen pintada, de vuelta en píxeles del análisis.
  const [left, top, right, bottom] =
    frame.space === "pixel"
      ? [0, 0, width / frame.scale, height / frame.scale]
      : [frame.box[0], frame.box[3], frame.box[2], frame.box[1]];
  return {
    coordinates: [
      [left, top],
      [right, top],
      [right, bottom],
      [left, bottom],
    ],
    width,
    height,
    data,
  };
}

/** Pinta `job` en un worker, que se lleva sus arrays. Si no hay workers o el worker falla, `fallback`, aquí. */
function paintAway(
  job: BurnedAreaJob,
  fallback: () => Uint8ClampedArray,
  signal?: AbortSignal,
) {
  if (typeof Worker === "undefined") return Promise.resolve(fallback());
  return new Promise<Uint8ClampedArray>((resolve, reject) => {
    const worker = new Worker(
      new URL("./burnedAreaWorker.ts", import.meta.url),
      { type: "module" },
    );
    const done = () => {
      worker.terminate();
      signal?.removeEventListener("abort", abort);
    };
    const abort = () => {
      done();
      reject(signal?.reason);
    };
    signal?.addEventListener("abort", abort);
    worker.onmessage = (event: MessageEvent<Uint8ClampedArray>) => {
      done();
      resolve(event.data);
    };
    worker.onerror = () => {
      done();
      resolve(fallback());
    };
    worker.postMessage(job, [job.points.buffer, job.rings.buffer]);
  });
}
