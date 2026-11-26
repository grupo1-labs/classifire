import { afterEach, describe, expect, it, vi } from "vitest";

import type { Analysis, Feature, Layer, Level } from "@/api/types";
import { makeAnalysis, makeLayer } from "@/viewer/fixtures";
import { BURNED_AREA_FILL, SAVED_ZONES_FILL } from "@/viewer/styles";

import {
  type BurnedAreaImage,
  type BurnedAreaJob,
  loadBurnedAreaImage,
  paintBurnedArea,
} from "./burnedAreaImage";

type LonLat = [number, number];

/** Un cuadrado de lon/lat (oeste, sur, este, norte) como anillo cerrado, en el sentido de las agujas del reloj. */
const ring = ([west, south, east, north]: [
  number,
  number,
  number,
  number,
]): LonLat[] => [
  [west, north],
  [east, north],
  [east, south],
  [west, south],
  [west, north],
];

/** Una zona de un nivel: sus anillos (el primero, el de fuera; los demás, sus huecos), en lon/lat. */
const zone = (level: Level, ...rings: LonLat[][]): Feature => ({
  type: "Feature",
  geometry: { type: "MultiPolygon", coordinates: [rings] },
  properties: { level, reasons: [] },
});

/** Un análisis situado en la caja (oeste, sur, este, norte) con un área quemada hecha de `zones`, en lon/lat. La
 *  imagen mide `grid` píxeles. */
function located(
  box: [number, number, number, number],
  zones: Feature[],
  grid = { width: 200, height: 200 },
): Analysis {
  const [west, south, east, north] = box;
  const burned: Layer = {
    ...makeLayer("burned_area", ["high"]),
    contours: {
      // En píxeles no se usan: el mapa dibuja en lon/lat.
      pixel: { type: "FeatureCollection", features: [] },
      lonlat: { type: "FeatureCollection", features: zones },
    },
  };
  return {
    ...makeAnalysis([burned]),
    grid,
    georeference: {
      source: "file",
      crs: "EPSG:4326",
      transform: [
        (east - west) / grid.width,
        0,
        west,
        0,
        -(north - south) / grid.height,
        north,
      ],
      corners_lonlat: [
        [west, north],
        [east, north],
        [east, south],
        [west, south],
      ],
      residual_m: null,
      inliers: null,
      reference_scene: null,
    },
  };
}

/** El RGBA del píxel en la fracción (u, v) de la imagen, de izquierda a derecha y de arriba abajo. */
function pixelAt(image: BurnedAreaImage, u: number, v: number): number[] {
  const x = Math.floor(u * image.width);
  const y = Math.floor(v * image.height);
  const i = 4 * (y * image.width + x);
  return [...image.data.slice(i, i + 4)];
}

const TRANSPARENT = [0, 0, 0, 0];
const probable = [...BURNED_AREA_FILL.color, BURNED_AREA_FILL.alpha.high];
const possible = [...BURNED_AREA_FILL.color, BURNED_AREA_FILL.alpha.nominal];

describe("la imagen del área quemada", () => {
  it("sus píxeles salen de los contornos: cada nivel con su tono; fuera y en los huecos, transparente", async () => {
    // Una caja de 0,1° de lado. Lo probable, en el cuarto de arriba a la izquierda, con un hueco en su centro; lo
    // posible, en el de abajo a la derecha.
    const analysis = located(
      [-4, 39.9, -3.9, 40],
      [
        zone(
          "high",
          ring([-4, 39.95, -3.95, 40]),
          ring([-3.98, 39.97, -3.97, 39.98]),
        ),
        zone("nominal", ring([-3.95, 39.9, -3.9, 39.95])),
      ],
    );

    const image = (await loadBurnedAreaImage(analysis))!;

    expect(pixelAt(image, 0.1, 0.1)).toEqual(probable);
    expect(pixelAt(image, 0.25, 0.25)).toEqual(TRANSPARENT); // el hueco
    expect(pixelAt(image, 0.75, 0.75)).toEqual(possible);
    expect(pixelAt(image, 0.75, 0.25)).toEqual(TRANSPARENT);
    expect(pixelAt(image, 0.25, 0.75)).toEqual(TRANSPARENT);
  });

  it("con el umbral en «Probable», solo lo probable", async () => {
    const analysis = located(
      [-4, 39.9, -3.9, 40],
      [
        zone("high", ring([-4, 39.95, -3.95, 40])),
        zone("nominal", ring([-3.95, 39.9, -3.9, 39.95])),
      ],
    );

    const image = (await loadBurnedAreaImage(analysis, undefined, {
      onlyHigh: true,
    }))!;

    expect(pixelAt(image, 0.1, 0.1)).toEqual(probable);
    expect(pixelAt(image, 0.75, 0.75)).toEqual(TRANSPARENT);
  });

  it("va en Mercator, como la estira MapLibre: de 30° a 60°, el paralelo 45 cae al 56,7 % de su alto", async () => {
    // En Mercator, y = asinh(tan φ): 0,5493 a 30°, 0,8814 a 45° y 1,3170 a 60°. Desde arriba, el 45 está a
    // (1,3170 − 0,8814) / (1,3170 − 0,5493) = 0,567 del alto; con la latitud lineal, a la mitad.
    const analysis = located(
      [-4, 30, -3, 60],
      [zone("high", ring([-4, 45, -3, 60]))],
    );

    const image = (await loadBurnedAreaImage(analysis))!;

    expect(pixelAt(image, 0.5, 0.55)).toEqual(probable);
    expect(pixelAt(image, 0.5, 0.58)).toEqual(TRANSPARENT);
  });

  it("sus esquinas son la caja de la huella, con los lados en meridianos y paralelos", async () => {
    const analysis = located(
      [-4, 39.9, -3.9, 40],
      [zone("high", ring([-4, 39.95, -3.95, 40]))],
    );
    // Una huella algo girada: la caja la cubre entera.
    analysis.georeference!.corners_lonlat = [
      [-4, 40.01],
      [-3.9, 40],
      [-3.91, 39.9],
      [-4.01, 39.91],
    ];

    const image = (await loadBurnedAreaImage(analysis))!;

    expect(image.coordinates).toEqual([
      [-4.01, 40.01],
      [-3.9, 40.01],
      [-3.9, 39.9],
      [-4.01, 39.9],
    ]);
  });

  it.each([
    [
      "Ávila-Madrid, de 9930 px: a un cuarto",
      { width: 9930, height: 6141 },
      2483,
    ],
    [
      "la Sierra Oeste, de 3864 px: a la mitad",
      { width: 3864, height: 2564 },
      1932,
    ],
    ["Niebla, de 2500 px: entera", { width: 2500, height: 1546 }, 2500],
  ])(
    "su lado mayor es el de la imagen del reto, entera, a la mitad o a un cuarto: %s",
    async (_case, grid, side) => {
      // La caja de Ávila-Madrid: en Mercator, 1,62 veces más ancha que alta.
      const analysis = located(
        [-4.937, 40.13, -3.488, 40.8117],
        [zone("high", ring([-4.5, 40.3, -4.4, 40.4]))],
        grid,
      );

      const image = (await loadBurnedAreaImage(analysis))!;

      expect(image.width).toBe(side);
      expect(image.height).toBeCloseTo(side / 1.6167, -1);
      expect(image.data.length).toBe(4 * image.width * image.height);
    },
  );

  it("sin georreferencia o sin los contornos en lon/lat, no hay imagen", async () => {
    const analysis = located(
      [-4, 39.9, -3.9, 40],
      [zone("high", ring([-4, 39.95, -3.95, 40]))],
    );
    const withoutLonLat: Analysis = {
      ...analysis,
      layers: analysis.layers.map((l) => ({
        ...l,
        contours: { ...l.contours!, lonlat: null },
      })),
    };

    expect(
      await loadBurnedAreaImage({ ...analysis, georeference: null }),
    ).toBeNull();
    expect(await loadBurnedAreaImage(withoutLonLat)).toBeNull();
  });
});

describe('en los píxeles del análisis, para el visor', () => {
  /** Un cuadrado de píxeles (x0, y0, x1, y1) como anillo cerrado. */
  const square = ([x0, y0, x1, y1]: [number, number, number, number]): LonLat[] => [
    [x0, y0],
    [x1, y0],
    [x1, y1],
    [x0, y1],
    [x0, y0],
  ]
  /** Un análisis sin georreferencia con un área quemada hecha de `zones`, en píxeles. */
  function unlocated(zones: Feature[], grid = { width: 200, height: 100 }): Analysis {
    const burned: Layer = {
      ...makeLayer('burned_area', ['high']),
      contours: { pixel: { type: 'FeatureCollection', features: zones }, lonlat: null },
    }
    return { ...makeAnalysis([burned]), grid }
  }

  it('sus píxeles salen de los contornos en píxeles, sin georreferencia: uno por píxel de la imagen', async () => {
    // Lo probable, a la izquierda, con un hueco de 10 × 10 px; lo posible, a la derecha.
    const analysis = unlocated([
      zone('high', square([0, 0, 100, 100]), square([40, 40, 50, 50])),
      zone('nominal', square([100, 0, 200, 100])),
    ])

    const image = (await loadBurnedAreaImage(analysis, undefined, { space: 'pixel' }))!

    expect([image.width, image.height]).toEqual([200, 100])
    expect(pixelAt(image, 0.005, 0.005)).toEqual(probable) // el píxel (1, 0)
    expect(pixelAt(image, 0.2, 0.4)).toEqual(TRANSPARENT) // el píxel (40, 40), en el hueco
    expect(pixelAt(image, 0.195, 0.4)).toEqual(probable) // el (39, 40), justo a su izquierda
    expect(pixelAt(image, 0.75, 0.5)).toEqual(possible)
  })

  it('a un cuarto si la imagen no cabe: sus esquinas, en píxeles del análisis, cubren la imagen entera', async () => {
    const analysis = unlocated([zone('high', square([0, 0, 4000, 4000]))], { width: 9930, height: 6141 })

    const image = (await loadBurnedAreaImage(analysis, undefined, { space: 'pixel' }))!

    expect([image.width, image.height]).toEqual([2483, 1536])
    // Cada píxel de la imagen, 4 del análisis: de 0 a 9932 y de 0 a 6144.
    expect(image.coordinates).toEqual([
      [0, 0],
      [9932, 0],
      [9932, 6144],
      [0, 6144],
    ])
    expect(pixelAt(image, 0.3, 0.5)).toEqual(probable) // x ≈ 2979, y ≈ 3072
    expect(pixelAt(image, 0.45, 0.5)).toEqual(TRANSPARENT) // x ≈ 4469
  })
})

describe('fuera del hilo principal', () => {
  /** Un worker de mentira en el borde: hace lo que `burnedAreaWorker.ts` (`then: 'paint'`), falla o no contesta. */
  class FakeWorker {
    static then: "paint" | "fail" | "hang" = "paint";
    static last: FakeWorker | null = null;
    onmessage: ((event: { data: Uint8ClampedArray }) => void) | null = null;
    onerror: (() => void) | null = null;
    transferred: unknown[] = [];
    terminated = false;
    constructor() {
      FakeWorker.last = this;
    }
    postMessage(job: BurnedAreaJob, transfer: unknown[]) {
      this.transferred = transfer;
      if (FakeWorker.then === "hang") return;
      setTimeout(() =>
        FakeWorker.then === "fail"
          ? this.onerror?.()
          : this.onmessage?.({ data: paintBurnedArea(job) }),
      );
    }
    terminate() {
      this.terminated = true;
    }
  }
  const analysis = () =>
    located(
      [-4, 39.9, -3.9, 40],
      [
        zone("high", ring([-4, 39.95, -3.95, 40])),
        zone("nominal", ring([-3.95, 39.9, -3.9, 39.95])),
      ],
    );

  afterEach(() => vi.unstubAllGlobals());

  it("la pinta en un worker, que se lleva los contornos sin copiarlos, y lo cierra al acabar", async () => {
    vi.stubGlobal("Worker", FakeWorker);
    FakeWorker.then = "paint";
    const image = (await loadBurnedAreaImage(analysis()))!;
    expect([pixelAt(image, 0.1, 0.1), pixelAt(image, 0.75, 0.75)]).toEqual([
      probable,
      possible,
    ]);
    expect(FakeWorker.last!.transferred).toHaveLength(2);
    expect(
      FakeWorker.last!.transferred.every((b) => b instanceof ArrayBuffer),
    ).toBe(true);
    expect(FakeWorker.last!.terminated).toBe(true);
  });

  it("si el worker falla, la pinta en el hilo principal", async () => {
    vi.stubGlobal("Worker", FakeWorker);
    FakeWorker.then = "fail";
    const image = (await loadBurnedAreaImage(analysis()))!;
    expect([pixelAt(image, 0.1, 0.1), pixelAt(image, 0.75, 0.75)]).toEqual([
      probable,
      possible,
    ]);
  });

  it("si se cierra el mapa (la señal se aborta), no la espera y cierra el worker", async () => {
    vi.stubGlobal("Worker", FakeWorker);
    FakeWorker.then = "hang";
    const cancel = new AbortController();
    const loading = loadBurnedAreaImage(analysis(), cancel.signal);
    cancel.abort();
    await expect(loading).rejects.toBeDefined();
    expect(FakeWorker.last!.terminated).toBe(true);
  });
});

describe("la imagen de las zonas que se salvaron", () => {
  it("dentro del perímetro del incendio y fuera del área quemada, verde; en lo quemado y fuera, transparente", async () => {
    // El perímetro, el cuadrado central de la mitad del lado; lo quemado, su cuarto de arriba a la izquierda.
    const analysis = located(
      [0, 0, 0.1, 0.1],
      [zone("high", ring([0, 0.05, 0.05, 0.1]))],
    );
    const burned = analysis.layers[0]!;
    burned.fire_perimeter = {
      lonlat: {
        type: "MultiPolygon",
        coordinates: [[ring([0, 0, 0.075, 0.1])]],
      },
    } as unknown as NonNullable<Layer["fire_perimeter"]>;
    const image = (await loadBurnedAreaImage(analysis, undefined, { saved: true }))!;
    expect(pixelAt(image, 0.25, 0.25)).toEqual(TRANSPARENT); // quemado
    expect(pixelAt(image, 0.25, 0.75)).toEqual([
      ...SAVED_ZONES_FILL.color,
      SAVED_ZONES_FILL.alpha,
    ]); // se salvó
    expect(pixelAt(image, 0.9, 0.75)).toEqual(TRANSPARENT); // fuera del perímetro
  });
});
