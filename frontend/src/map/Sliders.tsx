/** Los controles a la vista del mapa y del Visor (de lo que pidieron los mentores): la opacidad del relleno y el
 *  umbral de confianza, sin abrir «Capas ▾». */
import { useState } from "react";

import type { Level } from "@/api/types";

/** El nivel más bajo que se enseña: solo lo probable, lo probable y lo posible, o todo (con el nivel bajo). */
export type Threshold = "high" | "nominal" | "low";

export const THRESHOLDS: { value: Threshold; text: string }[] = [
  { value: "high", text: "Solo probable" },
  { value: "nominal", text: "Probable + posible" },
  { value: "low", text: "Todo" },
];

const RANK: Record<Level, number> = { high: 2, nominal: 1, low: 0 };

/** Si un nivel se enseña con el umbral. */
export function passes(level: Level, threshold: Threshold): boolean {
  return RANK[level] >= RANK[threshold];
}

/** El umbral de confianza: al abrir, «Todo», como antes. */
export function useThreshold() {
  const [threshold, setThreshold] = useState<Threshold>("low");
  return { threshold, setThreshold };
}

interface SlidersProps extends ReturnType<typeof useThreshold> {
  opacity: number;
  setOpacity: (opacity: number) => void;
  /** Si se enseña el umbral: con «Niveles de confianza» encendido y algo con niveles. */
  levels: boolean;
  /** Dónde van: en una barra encima de la imagen (el visor) o dentro de «Capas», cada uno con su rótulo (el
   *  mapa). */
  layout?: "bar" | "menu";
}

const ROW = { display: "flex", alignItems: "center", gap: 8 } as const;

/** La opacidad del relleno y, con «Niveles de confianza», el umbral de confianza: un slider de tres pasos y, a su
 *  lado, un botón por paso que lo pone en él. */
export function Sliders({
  opacity,
  setOpacity,
  threshold,
  setThreshold,
  levels,
  layout = "bar",
}: SlidersProps) {
  const step = THRESHOLDS.findIndex((t) => t.value === threshold);
  const menu = layout === "menu";
  return (
    <div
      className={menu ? "map-sliders" : "map-ctrl"}
      style={menu ? undefined : ROW}
    >
      <label>
        {menu ? (
          <span className="eyebrow">Opacidad del relleno</span>
        ) : (
          "Relleno"
        )}
        <input
          type="range"
          aria-label="Opacidad del relleno"
          min={0}
          max={1}
          step={0.05}
          value={opacity}
          onChange={(e) => setOpacity(Number(e.target.value))}
          aria-valuetext={`${Math.round(opacity * 100)} %`}
        />
      </label>
      {levels && menu && <span className="eyebrow">Umbral de confianza</span>}
      {levels && (
        <div style={ROW}>
          <input
            type="range"
            aria-label="Umbral de confianza"
            min={0}
            max={THRESHOLDS.length - 1}
            step={1}
            value={step}
            onChange={(e) =>
              setThreshold(THRESHOLDS[Number(e.target.value)]!.value)
            }
            aria-valuetext={THRESHOLDS[step]!.text}
          />
          {THRESHOLDS.map(({ value, text }) => (
            <button
              key={value}
              type="button"
              aria-pressed={threshold === value}
              style={{
                fontWeight: threshold === value ? 700 : 400,
                opacity: threshold === value ? 1 : 0.7,
              }}
              onClick={() => setThreshold(value)}
            >
              {text}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
