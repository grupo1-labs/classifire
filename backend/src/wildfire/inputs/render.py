"""Del render a la reflectancia: las inversas y la detección del render de R01.

Portado de `research/prototipos/r1-render/render.py` (entregable: `research/teledeteccion/
render-a-reflectancia.md`), con los mismos valores. Los renders, con sus nombres de R01:

- `linear` (lineal ×2,5): el genérico de Sentinel Hub y el de nuestros casos `png-lineal`.
- `hcv` (`HighlightCompressVisualizer(0, 0.4)`): la SWIR por defecto de Copernicus Browser. Igual que el
  lineal hasta ρ = 0,368; por encima comprime hasta 0,8.
- `hoc` (Highlight Optimized Natural Color de Copernicus Browser): ∛(0,6·ρ), lineal por debajo de 0,15.
- `cb_optimized` (`cb_optimizado`, "L2A optimized"): la True Color por defecto de Copernicus Browser.

Las imágenes llegan como canales de 8 bits, (3, alto, ancho), o en float32 si son el render sin cuantizar de
un TIFF. Las inversas devuelven reflectancia `float32` y no restan ningún offset: la exportación ya lo trae
restado (R12).
"""

import math
import os
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Literal

import numpy as np
import numpy.typing as npt

from wildfire.core.scene import BoolArray, FloatArray, ImageFormat, Render, RenderName

Channels = npt.NDArray[np.uint8]  # un canal por fila del primer eje: (canales, alto, ancho) o (canales, n)

# Lo que se supone cuando la detección no distingue el render: los de Copernicus Browser por defecto.
DEFAULT_TRUE_COLOR_RENDER: RenderName = "cb_optimized"
DEFAULT_SWIR_RENDER: RenderName = "hcv"

GAIN = 2.5
HCV_MAX = 0.4
HCV_KNEE = 0.92
HCV_SLOPE = (1 - HCV_KNEE) / (2 - HCV_KNEE)  # highlightFactor, con clipPoint = 2
HOC_CUT = 0.15
HOC_SLOPE = 2.9876031644  # cbrt(0,6·0,15)/0,15: la curva es continua en el corte

# Constantes literales del script L2A optimized de Copernicus Browser
MAX_R, MID_R, SAT, GAMMA, G_OFF = 3.0, 0.13, 1.2, 1.8, 0.01
G_OFF_POW = G_OFF**GAMMA
G_OFF_RANGE = (1 + G_OFF) ** GAMMA - G_OFF_POW
K = MID_R / MAX_R  # adj() con tx = midR, ty = 1, maxC = maxR
SRGB_EXP = 0.41666666666  # el script usa este literal, no 1/2,4


def _inv_hcv(y: np.ndarray) -> np.ndarray:
    return np.where(y > HCV_KNEE, HCV_KNEE + (y - HCV_KNEE) / HCV_SLOPE, y) * HCV_MAX


def _inv_hoc(y: np.ndarray) -> np.ndarray:
    return np.where(y > HOC_SLOPE * HOC_CUT, y**3 / 0.6, y / HOC_SLOPE)


def _inv_srgb(s: np.ndarray) -> np.ndarray:
    return np.where(s <= 12.92 * 0.0031308, s / 12.92, ((s + 0.055) / 1.055) ** (1 / SRGB_EXP))


def _inv_adj_gamma(y: np.ndarray) -> np.ndarray:
    return (y * G_OFF_RANGE + G_OFF_POW) ** (1 / GAMMA) - G_OFF


def _inv_adj(y: np.ndarray) -> np.ndarray:
    # adj() con ty = 1 es la raíz pequeña de K·ar² − B·ar + K·y = 0, con B = 1 + y(2K − 1).
    # Como el producto de raíces es y, se calcula como y / raíz grande (sin cancelación).
    b = 1 + y * (2 * K - 1)
    big = (b + np.sqrt(np.maximum(b * b - 4 * K * K * y, 0))) / (2 * K)
    return np.divide(y, big, out=np.zeros_like(y), where=big > 0) * MAX_R


_DN = np.arange(256) / 255
# Las inversas que solo dependen del DN de su canal: una tabla de 256 valores.
_PER_CHANNEL: dict[RenderName, FloatArray] = {
    "linear": (_DN / GAIN).astype(np.float32),
    "hcv": _inv_hcv(_DN).astype(np.float32),
    "hoc": _inv_hoc(_DN).astype(np.float32),
}
_SRGB = _inv_srgb(_DN).astype(np.float32)
# En `cb_optimized`, una vez deshecho el realce de color (×1,2), gamma⁻¹ y adj⁻¹ solo dependen de un valor
# en [0, 1]: se tabulan una vez (~45 ms al importar) con las funciones de R01 en float64 y 2²⁰ pasos. Frente a
# R01, en las 256³ combinaciones de DN, el error es < 3·10⁻⁶ de reflectancia con ρ ≤ 1; llega a 1,6·10⁻⁵
# con ρ > 1 y a 7·10⁻⁵ con algún canal en 0 o en 255 (que va como recorte). El escalón de 8 bits en grises
# es ≥ 3·10⁻⁴. Con 3864 × 2564 px, la True Color tarda 0,35 s, frente a 0,6–1 s con la cuenta en float32
# y unos 5 s con la de R01 en float64.
_FINE_STEPS = 1 << 20
_FINE = _inv_adj(_inv_adj_gamma(np.linspace(0, 1, _FINE_STEPS + 1))).astype(np.float32)


def _invert_cb_optimized(s: list[FloatArray]) -> list[FloatArray]:
    """Del sRGB ya linealizado de los tres canales a la reflectancia."""
    # El realce de color ×1,2 conserva la media de los tres canales: x = m + (s − m)/1,2. En pasos de la
    # tabla fina, con +0,5 para quedarse con el paso más cercano.
    mean = (s[0] + s[1] + s[2]) * np.float32((1 - 1 / SAT) / 3 * _FINE_STEPS) + np.float32(0.5)
    out = []
    for channel in s:
        x = channel * np.float32(_FINE_STEPS / SAT)
        x += mean
        np.clip(x, 0, _FINE_STEPS, out=x)
        out.append(_FINE[x.astype(np.intp)])
    return out


# Las mismas inversas sin tabla, para el render sin cuantizar de un TIFF float32.
_CONTINUOUS = {"linear": lambda y: y / GAIN, "hcv": _inv_hcv, "hoc": _inv_hoc}


# Una imagen grande se invierte por franjas de filas de ~128 kpx, en varios hilos: así las cuentas
# intermedias caben en la caché, y numpy suelta el GIL en las tablas y en las cuentas. Con la True Color de
# Ávila-Madrid (61 Mpx), en el PC de desarrollo con carga, 1,3 s → 0,4 s con 4 u 8 hilos; con 16 no iba más
# rápido, porque manda la memoria. El pico del 255 va igual.
STRIPE_PX = 1 << 17
THREADS = min(os.cpu_count() or 1, 8)


def _stripes(channels: Channels | FloatArray) -> list[slice]:
    """Las franjas de filas de unos canales (canales, alto, ancho), o de píxeles si van como (canales, n)."""
    step = max(1, STRIPE_PX // math.prod(channels.shape[2:]))
    rows = max(channels.shape[1], 1)  # sin filas, una franja vacía: sale lo mismo que de una vez
    return [slice(start, start + step) for start in range(0, rows, step)]


def _each[T](function: Callable[[slice], T], stripes: list[slice]) -> list[T]:
    """`function` con cada franja, en varios hilos."""
    with ThreadPoolExecutor(THREADS) as pool:
        return list(pool.map(function, stripes))


def invert(render: RenderName, channels: Channels | FloatArray) -> list[FloatArray]:
    """Reflectancia de cada canal. `cb_optimized` mezcla los tres canales, así que los necesita juntos.

    En 8 bits, con tablas; en float32 (el render sin cuantizar de un TIFF), con las mismas inversas. Va por
    franjas: cada píxel solo depende de sí mismo, así que sale idéntico bit a bit.
    """
    stripes = _stripes(channels)
    if len(stripes) == 1:
        return _invert(render, channels)
    bands = [np.empty(channels.shape[1:], np.float32) for _ in channels]

    def stripe(part: slice) -> None:
        for band, values in zip(bands, _invert(render, channels[:, part]), strict=True):
            band[part] = values

    _each(stripe, stripes)
    return bands


def _invert(render: RenderName, channels: Channels | FloatArray) -> list[FloatArray]:
    quantized = channels.dtype == np.uint8
    if render == "cb_optimized":
        srgb = [_SRGB[c] if quantized else np.asarray(_inv_srgb(c), np.float32) for c in channels]
        return _invert_cb_optimized(srgb)
    if quantized:
        return [_PER_CHANNEL[render][c] for c in channels]
    return [np.asarray(_CONTINUOUS[render](c), np.float32) for c in channels]


# --- Renders directos: de la reflectancia a 8 bits, para enseñar las bandas en bruto ---------------
# Solo los dos de Copernicus Browser por defecto ("Bandas en bruto"). El L2A optimizado va con dos
# tablas: adj y gamma por canal, en pasos de 10⁻⁵ de reflectancia hasta su tope (maxR = 3), y el sRGB, en
# 2¹⁶ pasos. Frente a las funciones de R01 en float64, difieren en 1 nivel como mucho; con 3864 × 2564 px,
# la True Color tarda ~0,4 s (~1 s con la cuenta en float32).

_REFL_STEPS = 100_000  # pasos por unidad de reflectancia
_SRGB_STEPS = 1 << 16


def _to_8bit(values: FloatArray) -> Channels:
    return np.round(np.clip(values, 0, 1) * 255).astype(np.uint8)


def render_hcv(refl: FloatArray) -> Channels:
    """hcv sobre (canales, alto, ancho): la SWIR por defecto de Copernicus Browser."""
    v = refl * np.float32(1 / HCV_MAX)
    return _to_8bit(np.where(v > HCV_KNEE, HCV_KNEE + (v - HCV_KNEE) * np.float32(HCV_SLOPE), v))


def _adj_gamma_forward(refl: np.ndarray) -> np.ndarray:
    ar = np.clip(refl / MAX_R, 0, 1)
    adj = ar * (ar * K - 1) / (ar * (2 * K - 1) - K)
    return ((adj + G_OFF) ** GAMMA - G_OFF_POW) / G_OFF_RANGE


def _srgb_forward(s: np.ndarray) -> np.ndarray:
    return np.where(s <= 0.0031308, 12.92 * s, 1.055 * np.power(s, SRGB_EXP) - 0.055)


_LIN = _adj_gamma_forward(np.arange(int(MAX_R * _REFL_STEPS) + 1) / _REFL_STEPS).astype(np.float32)
_SRGB_FORWARD = np.round(np.clip(_srgb_forward(np.linspace(0, 1, _SRGB_STEPS + 1)), 0, 1) * 255).astype(
    np.uint8
)


def render_cb_optimized(refl: FloatArray) -> Channels:
    """El L2A optimizado sobre (3, alto, ancho) con B04, B03 y B02: adj, gamma, realce ×1,2 y sRGB."""
    steps = refl * np.float32(_REFL_STEPS) + np.float32(0.5)
    np.clip(steps, 0, len(_LIN) - 1, out=steps)
    lin = _LIN[steps.astype(np.intp)]
    mixed = (lin[0] + lin[1] + lin[2]) * np.float32((1 - SAT) / 3) + lin * np.float32(SAT)
    mixed *= np.float32(_SRGB_STEPS)
    mixed += np.float32(0.5)
    np.clip(mixed, 0, _SRGB_STEPS, out=mixed)
    return _SRGB_FORWARD[mixed.astype(np.intp)]


def clip_masks(render: RenderName, channels: Channels | FloatArray) -> list[BoolArray]:
    """El recorte de cada canal: un 255 solo dice que la reflectancia llegaba al tope del render.

    En `cb_optimized` el realce de color mezcla los tres canales: un canal en 0 o en 255 hace poco fiable
    el píxel entero, así que los tres llevan la misma máscara.

    En float32 no hay 255: solo recorta lo que el propio render deja en su tope. hcv y `cb_optimized` lo
    acotan a [0, 1]; el lineal y `hoc` no tienen tope, y lo que pasa de 1 es dato.
    """
    if channels.dtype != np.uint8:
        top = channels >= 1
        if render == "cb_optimized":
            return [(top | (channels <= 0)).any(axis=0)] * len(channels)
        return list(top) if render == "hcv" else [np.zeros(channels.shape[1:], np.bool_)] * len(channels)
    if render == "cb_optimized":
        return [((channels == 0) | (channels == 255)).any(axis=0)] * len(channels)
    return [c == 255 for c in channels]


# --- Detección del render (R01 §6) ---------------------------------------------------------------

KNEE_DN = 235  # bajo la rodilla, el B04 de la SWIR vale DN/255·0,4 tanto en lineal como en hcv
RESIDUAL_MAX = 0.02  # si ninguna hipótesis baja de aquí, el render de la True Color no se distingue
PEAK_LINEAR = 0.1  # pico_255 por encima: lineal; por debajo: hcv
# Con la SWIR en JPEG, la compresión sube el pico de una hcv. La básica del 24 jul recomprimida con Pillow da
# 0,055 a calidad 92 (la de Copernicus Browser), 0,10 a 82 y 0,13–0,15 de 75 a 50: con el 0,1 salía lineal,
# y su B12 en 255 valía 0,40 en vez de 0,8. Las SWIR lineales en JPEG dan 0,36–0,42: los casos `jpg`
# (calidad 85) y el png-lineal del 24 jul recomprimido de 95 a 50. La True Color sigue con el 0,1: su pico
# solo decide dentro de la familia lineal.
PEAK_LINEAR_JPEG_SWIR = 0.25
PEAK_MIN_PX = 1000
SAMPLE_PX = 1e6  # los residuos son una mediana: con ~1 Mpx basta


def peak_255(channels: Channels, valid: BoolArray | None = None) -> float | None:
    """Píxeles en 255 entre los de 236–254, en el canal con más píxeles en ese tramo.

    En lineal, 255 recoge todo lo que pasa de ρ = 0,4 y 236–254 solo ρ 0,39–0,40: sale alto. En hcv,
    236–254 cubre ρ 0,39–0,78 y 255 solo ρ ≥ 0,79: sale casi 0. None si hay menos de 1000 píxeles en
    236–255 o todos tienen el mismo DN: falta muestra. Va sobre la imagen entera, porque el mínimo es
    absoluto, y solo con los píxeles de `valid` si se da. Va por franjas, como `invert`: los histogramas de
    las franjas se suman.
    """

    def histograms(part: slice) -> npt.NDArray[np.intp]:
        counts: list[npt.NDArray[np.intp]] = []
        for c in channels[:, part]:
            top = c >= 236
            if valid is not None:
                top &= valid[part]
            counts.append(np.bincount(c[top], minlength=256)[236:])
        return np.array(counts)

    best: tuple[int, float] | None = None
    for h in np.sum(_each(histograms, _stripes(channels)), axis=0):
        bright, unclipped = int(h.sum()), int(h[:-1].sum())
        if (
            bright >= PEAK_MIN_PX
            and unclipped > 0
            and np.count_nonzero(h) > 1
            and (best is None or bright > best[0])
        ):
            best = (bright, float(h[-1] / unclipped))
    return None if best is None else best[1]


@dataclass(frozen=True)
class RenderDetection:
    """El render de cada imagen y las pruebas en que se apoya (para la ficha y el triaje).

    - `residuals`: mediana de |B04 de la True Color invertida − B04 de la SWIR| con cada hipótesis.
    - `peaks`: `peak_255` de cada imagen.
    """

    true_color: Render
    swir: Render
    residuals: Mapping[RenderName, float]
    peaks: Mapping[Literal["true_color", "swir"], float | None]


def _linear_or_hcv(peak: float | None, limit: float, otherwise: Render) -> Render:
    if peak is None:
        return otherwise
    return Render("linear" if peak > limit else "hcv", "detected")


def detect_render(
    true_color: Channels, swir: Channels, swir_format: ImageFormat, valid: BoolArray | None = None
) -> RenderDetection:
    """`detectar_render` de R01, solo con las dos imágenes, ya en la misma cuadrícula.

    - True Color: el B04 de la SWIR (su tercer canal) vale lo mismo en lineal y en hcv bajo la rodilla. Gana
      la hipótesis cuya inversa del canal rojo se le parece más; entre lineal y hcv decide `peak_255`, con
      `PEAK_LINEAR`.
    - SWIR: lineal o hcv según `peak_255`, con `PEAK_LINEAR` o, si la SWIR llegó en JPEG (`swir_format`),
      con `PEAK_LINEAR_JPEG_SWIR`.
    - Lo que no se distingue se supone y queda como "assumed": el preset de Copernicus Browser, salvo que
      los residuos den la familia lineal/hcv sin que el pico decida; entonces, lineal.
    - `valid`: los píxeles que cuentan. Lo transparente o lo dibujado encima puede tener cualquier color.
    """
    if true_color.shape != swir.shape:
        raise ValueError(f"True Color {true_color.shape} y SWIR {swir.shape} deben medir lo mismo")
    peaks: dict[Literal["true_color", "swir"], float | None] = {
        "true_color": peak_255(true_color, valid),
        "swir": peak_255(swir, valid),
    }
    step = max(1, int(np.sqrt(true_color.shape[1] * true_color.shape[2] / SAMPLE_PX)))
    tc, b04 = true_color[:, ::step, ::step], swir[2, ::step, ::step]
    usable = (b04 > 0) & (b04 < KNEE_DN) & ((tc > 0) & (tc < 255)).all(axis=0)
    if valid is not None:
        usable &= valid[::step, ::step]
    tc, b04_swir = tc[:, usable], b04[usable] * np.float32(HCV_MAX / 255)
    residuals: dict[RenderName, float] = {}
    for name in ("linear", "hoc", "cb_optimized"):
        red = invert(name, tc)[0]
        residuals[name] = float(np.median(np.abs(red - b04_swir))) if red.size else np.inf

    best = min(residuals, key=lambda name: residuals[name])
    if residuals[best] >= RESIDUAL_MAX:
        tc_render = Render(DEFAULT_TRUE_COLOR_RENDER, "assumed")
    elif best == "linear":
        tc_render = _linear_or_hcv(peaks["true_color"], PEAK_LINEAR, Render("linear", "assumed"))
    else:
        tc_render = Render(best, "detected")
    swir_limit = PEAK_LINEAR_JPEG_SWIR if swir_format == "jpeg" else PEAK_LINEAR
    swir_render = _linear_or_hcv(peaks["swir"], swir_limit, Render(DEFAULT_SWIR_RENDER, "assumed"))
    return RenderDetection(tc_render, swir_render, residuals, peaks)
