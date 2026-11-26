"""Renders de Sentinel-2 a 8 bits y sus inversas (R01).

Cada render tiene su función directa (reflectancia -> valores 0..1 antes de pasar a
8 bits) y su inversa (PNG de 8 bits -> reflectancia). Las inversas devuelven también
una máscara de píxeles saturados, donde la inversa no es fiable.

Renders (fuentes en research/teledeteccion/render-a-reflectancia.md):
    lineal        [2.5·B, 2.5·B, 2.5·B], preset genérico de Sentinel Hub
    hcv           HighlightCompressVisualizer(0, 0.4): la capa SWIR por defecto de Copernicus
                  Browser (y el True Color por defecto de EO Browser). Igual que el lineal
                  hasta ρ = 0,368; por encima comprime hasta ρ = 0,8
    hoc           "Highlight Optimized Natural Color" de Copernicus Browser: cbrt(0.6·ρ),
                  con tramo lineal por debajo de ρ = 0,15
    cb_optimizado "Sentinel-2 L2A optimized True Color", el True Color por defecto
                  de Copernicus Browser
"""

import numpy as np

GANANCIA = 2.5

# Constantes literales del script L2A optimized de Copernicus Browser
MAX_R, MID_R, SAT, GAMMA, G_OFF = 3.0, 0.13, 1.2, 1.8, 0.01
G_OFF_POW = G_OFF ** GAMMA
G_OFF_RANGE = (1 + G_OFF) ** GAMMA - G_OFF_POW
K = MID_R / MAX_R  # adj() con tx = midR, ty = 1, maxC = maxR
SRGB_EXP = 0.41666666666  # el script usa este literal, no 1/2.4


def a_8bit(rgb):
    """Valores 0..1 -> uint8 con redondeo, como los PNG de los casos de prueba."""
    return (np.nan_to_num(np.clip(rgb, 0, 1)) * 255).round().astype("uint8")


def _saturados(v8, cero=True):
    """Píxeles con algún canal extremo: posible recorte o redondeo.
    En cb_optimizado, la mezcla impide tratar cada estimación como una cota."""
    # sRGB(1) puede quedar una ULP por debajo de 1 antes de cuantizar.
    return ((v8 >= np.nextafter(255.0, -np.inf)) | (cero & (v8 == 0))).any(axis=-1)


# --- lineal ---------------------------------------------------------------------

def lineal(refl):
    return refl * GANANCIA


def inv_lineal(v8):
    return v8.astype("float64") / 255 / GANANCIA, _saturados(v8)


# --- HighlightCompressVisualizer -------------------------------------------------

HCV_RODILLA = 0.92
HCV_PENDIENTE = (1 - HCV_RODILLA) / (2 - HCV_RODILLA)  # highlightFactor, con clipPoint = 2


def hcv(refl, minimo=0.0, maximo=0.4):
    v = (refl - minimo) / (maximo - minimo)
    return np.clip(np.where(v > HCV_RODILLA, HCV_RODILLA + (v - HCV_RODILLA) * HCV_PENDIENTE, v), 0, 1)


def inv_hcv(v8, minimo=0.0, maximo=0.4):
    y = v8.astype("float64") / 255
    v = np.where(y > HCV_RODILLA, HCV_RODILLA + (y - HCV_RODILLA) / HCV_PENDIENTE, y)
    return minimo + v * (maximo - minimo), _saturados(v8)


# --- Highlight Optimized --------------------------------------------------------

HOC_CORTE = 0.15
HOC_PENDIENTE = 2.9876031644  # cbrt(0.6·0.15)/0.15: la curva es continua en el corte


def hoc(refl):
    return np.where(refl > HOC_CORTE, np.cbrt(0.6 * np.maximum(refl, 0)), HOC_PENDIENTE * refl)


def inv_hoc(v8):
    y = v8.astype("float64") / 255
    return np.where(y > HOC_PENDIENTE * HOC_CORTE, y ** 3 / 0.6, y / HOC_PENDIENTE), _saturados(v8)


# --- L2A optimized de Copernicus Browser ----------------------------------------

def _adj(a):
    ar = np.clip(a / MAX_R, 0, 1)
    return ar * (ar * K - 1) / (ar * (2 * K - 1) - K)


def _inv_adj(y):
    # adj() con ty = 1 es la raíz pequeña de K·ar² − B·ar + K·y = 0, con B = 1 + y(2K − 1).
    # Como el producto de raíces es y, se calcula como y / raíz grande (sin cancelación).
    b = 1 + y * (2 * K - 1)
    grande = (b + np.sqrt(np.maximum(b * b - 4 * K * K * y, 0))) / (2 * K)
    return np.divide(y, grande, out=np.zeros_like(y), where=grande > 0) * MAX_R


def _adj_gamma(b):
    return ((b + G_OFF) ** GAMMA - G_OFF_POW) / G_OFF_RANGE


def _inv_adj_gamma(y):
    return (y * G_OFF_RANGE + G_OFF_POW) ** (1 / GAMMA) - G_OFF


def _srgb(c):
    return np.where(c <= 0.0031308, 12.92 * c, 1.055 * np.power(np.maximum(c, 0), SRGB_EXP) - 0.055)


def _inv_srgb(s):
    return np.where(s <= 12.92 * 0.0031308, s / 12.92, ((s + 0.055) / 1.055) ** (1 / SRGB_EXP))


def cb_optimizado(refl):
    """refl: (..., 3) con B04, B03, B02. Devuelve 0..1 antes de cuantizar."""
    lin = _adj_gamma(_adj(refl))
    media = lin.mean(axis=-1, keepdims=True)
    return _srgb(np.clip(media * (1 - SAT) + lin * SAT, 0, 1))


def inv_cb_optimizado(v8):
    s = _inv_srgb(v8.astype("float64") / 255)
    # La saturación mantiene la media de los tres canales: x = m + (s − m)/SAT
    media = s.mean(axis=-1, keepdims=True)
    lin = np.clip(media + (s - media) / SAT, 0, 1)
    # La saturación puede llevar un canal por debajo de 0 y recortarlo: el 0 también satura
    return _inv_adj(_inv_adj_gamma(lin)), _saturados(v8, cero=True)


RENDERS = {
    "lineal": (lineal, inv_lineal),
    "hcv": (hcv, inv_hcv),
    "hoc": (hoc, inv_hoc),
    "cb_optimizado": (cb_optimizado, inv_cb_optimizado),
}


def pico_255(v8):
    """Píxeles en 255 entre los de 236–254, en el canal con más píxeles en ese tramo.

    En lineal, 255 recoge todo lo que pasa de ρ = 0,4 y 236–254 solo ρ 0,39–0,40: el
    cociente sale alto. En hcv, 236–254 cubre ρ 0,39–0,78 y 255 solo ρ ≥ 0,79: sale casi 0.
    Medido (research/teledeteccion/render-a-reflectancia.md §6): SWIR lineal 0,36–2,3 y hcv
    ≤ 0,016; True Color lineal 0,18–8 y hcv ≤ 0,18 con nubes. Devuelve None si hay menos de
    1000 píxeles en 236–255 o todos tienen el mismo DN: falta muestra para el cociente.
    Las inversas difieren desde DN 235. Calcúlalo sobre la
    imagen entera, porque el mínimo es absoluto.
    """
    mejor = None
    for c in range(v8.shape[-1]):
        h = np.bincount(v8[..., c].ravel(), minlength=256)
        brillantes = h[236:].sum()
        no_recortados = h[236:255].sum()
        if (brillantes >= 1000 and no_recortados > 0 and np.count_nonzero(h[236:]) > 1
                and (mejor is None or brillantes > mejor[0])):
            mejor = (brillantes, h[255] / no_recortados)
    return None if mejor is None else float(mejor[1])


def detectar_render(tc, swir, umbral=0.02, umbral_pico=0.1):
    """Elige el render de cada PNG solo con las imágenes.

    True Color: el canal azul del SWIR (B12-B8A-B04 o B12-B8-B4) es B04, que bajo la rodilla
    (DN < 235) vale DN/255·0,4 tanto en lineal como en hcv. Bajo la hipótesis correcta, la
    inversa del canal rojo del True Color coincide con él. Entre lineal y hcv, que coinciden
    bajo la rodilla, decide pico_255(). SWIR: lineal o hcv según pico_255(); si no se
    distingue devuelve "desconocido"; elegir el preset por defecto es una suposición aparte.
    tc y swir: uint8 (alto, ancho, 3) del mismo tamaño. Devuelve (render_tc, render_swir,
    detalle); render_tc = "desconocido" si ninguna hipótesis baja de `umbral`.
    Un residuo bajo no demuestra que el SWIR contenga B04. Ambos renders pueden ser
    "desconocido" si faltan píxeles claros para separar lineal de hcv.
    """
    if tc.shape != swir.shape:
        raise ValueError(f"True Color {tc.shape} y SWIR {swir.shape} deben medir lo mismo: lleva uno a la malla del otro")
    picos = {"tc": pico_255(tc), "swir": pico_255(swir)}
    # Los residuos son una mediana: con ~1 Mpx basta, y la imagen entera tarda segundos
    paso = max(1, int(np.sqrt(tc.shape[0] * tc.shape[1] / 1e6)))
    tc, swir = tc[::paso, ::paso], swir[::paso, ::paso]
    b04_swir = swir[..., 2].astype("float64") / 255 * 0.4
    bajo_rodilla = (swir[..., 2] > 0) & (swir[..., 2] < 235)
    residuos = {}
    for nombre in ("lineal", "hoc", "cb_optimizado"):
        est, sat_tc = RENDERS[nombre][1](tc)
        ok = bajo_rodilla & ~sat_tc & (tc > 0).all(axis=-1)
        residuos[nombre] = float(np.median(np.abs(est[..., 0] - b04_swir)[ok])) if ok.any() else np.inf

    def lineal_o_hcv(pico):
        if pico is None:
            return "desconocido"
        return "lineal" if pico > umbral_pico else "hcv"

    render_tc = min(residuos, key=residuos.get)
    if residuos[render_tc] >= umbral:
        render_tc = "desconocido"
    elif render_tc == "lineal":
        render_tc = lineal_o_hcv(picos["tc"])
    return render_tc, lineal_o_hcv(picos["swir"]), {"residuos": residuos, "picos_255": picos}
