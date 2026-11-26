// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { useLayerToggles } from "./mapControls";
import { passes, Sliders, useThreshold } from "./Sliders";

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

function Shown({ levels = true }: { levels?: boolean }) {
  const toggles = useLayerToggles();
  const threshold = useThreshold();
  return (
    <>
      <Sliders {...toggles} {...threshold} levels={levels} />
      <output>{`${toggles.opacity} ${threshold.threshold}`}</output>
    </>
  );
}

const state = () => page.querySelector("output")!.textContent;
const presets = () => [
  ...page.querySelectorAll<HTMLButtonElement>("button[aria-pressed]"),
];
const thresholdSlider = () =>
  page.querySelector<HTMLInputElement>(
    'input[aria-label="Umbral de confianza"]',
  );
function slide(input: HTMLInputElement, value: string) {
  act(() => {
    Object.getOwnPropertyDescriptor(
      HTMLInputElement.prototype,
      "value",
    )!.set!.call(input, value);
    input.dispatchEvent(new Event("input", { bubbles: true }));
  });
}

it("la opacidad del relleno, a la vista: empieza en la de la maqueta y se mueve", () => {
  act(() => root.render(<Shown />));
  const slider = page.querySelector<HTMLInputElement>(
    'input[aria-label="Opacidad del relleno"]',
  )!;
  expect(slider.value).toBe("0.8");
  slide(slider, "0.3");
  expect(state()).toBe("0.3 low");
});

it("el umbral de confianza: un slider de tres pasos, que empieza en «Todo», y un botón por paso", () => {
  act(() => root.render(<Shown />));
  expect(thresholdSlider()!.value).toBe("2");
  expect(
    presets().map(
      (b) =>
        `${b.getAttribute("aria-pressed") === "true" ? "●" : "○"} ${b.textContent}`,
    ),
  ).toEqual(["○ Solo probable", "○ Probable + posible", "● Todo"]);
  act(() => presets()[0]!.click());
  expect(state()).toBe("0.8 high");
  expect(thresholdSlider()!.value).toBe("0");
  slide(thresholdSlider()!, "1");
  expect(state()).toBe("0.8 nominal");
  expect(presets()[1]!.getAttribute("aria-pressed")).toBe("true");
});

it("sin «Niveles de confianza», solo la opacidad", () => {
  act(() => root.render(<Shown levels={false} />));
  expect(thresholdSlider()).toBeNull();
  expect(presets()).toEqual([]);
});

it("qué niveles pasan cada umbral", () => {
  expect(
    (["high", "nominal", "low"] as const).map((l) => passes(l, "high")),
  ).toEqual([true, false, false]);
  expect(
    (["high", "nominal", "low"] as const).map((l) => passes(l, "nominal")),
  ).toEqual([true, true, false]);
  expect(
    (["high", "nominal", "low"] as const).map((l) => passes(l, "low")),
  ).toEqual([true, true, true]);
});
