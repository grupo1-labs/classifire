"""Temperatura, fracción ardiendo y potencia radiativa (FRP) del fuego con B11 y B12 (R03).

Modelo de un píxel con fuego (inversión bibanda de Dozier, 1981), en radiancia:

    L(banda) = L_fondo(banda) + τ(banda) · p · B_banda(T)

- L_fondo: lo que el píxel mediría sin fuego (sol reflejado + atmósfera). Se estima con los
  píxeles vecinos sin fuego. La emisión del suelo a ~300 K es despreciable en el SWIR.
- p: fracción del píxel que arde (en rigor p·ε, la emisividad va incluida).
- B_banda(T): Planck promediada con la respuesta espectral de la banda.
- τ: transmitancia de la atmósfera hacia arriba.

Con dos bandas hay dos incógnitas: el cociente ΔL12/ΔL11 solo depende de T; luego p sale de
ΔL12. La potencia radiativa del píxel es FRP = p · A · σ · T⁴ bajo la aproximación de cuerpo
gris: la emisividad SWIR debe coincidir con la integrada en toda la emisión.

Unidades: λ en µm, radiancia en W·m⁻²·sr⁻¹·µm⁻¹, T en K, FRP en W.
"""

import numpy as np
from scipy import ndimage as ndi

C1 = 1.191042972e8  # 2hc², W·µm⁴·m⁻²·sr⁻¹
C2 = 1.4387768775e4  # hc/k, µm·K
SIGMA = 5.670374419e-8  # Stefan-Boltzmann, W·m⁻²·K⁻⁴
AREA_PX = 400.0  # m², píxel de 20 m
T_MALLA = np.arange(400.0, 2500.5, 0.5)  # K; por debajo de 400 K no hay combustión que medir en SWIR


def planck(lam_um, t):
    """Radiancia espectral de un cuerpo negro."""
    return C1 / lam_um**5 / np.expm1(C2 / (lam_um * t))


def radiancia_banda(t, banda):
    """Planck promediada con la respuesta espectral (SRF) de la banda: dict con srf_nm y srf."""
    ini, fin, paso = banda["srf_nm"]
    lam = np.arange(ini, fin + paso / 2, paso) / 1000
    w = np.asarray(banda["srf"], dtype=float)
    assert lam.size == w.size, "la SRF no cuadra con su rango"
    t = np.asarray(t, dtype=float)
    return (planck(lam, t[..., None]) * w).sum(-1) / w.sum()


def factor_radiancia(md, banda):
    """ρ_TOA -> radiancia: L = ρ · E0 · U · cos(θs) / π."""
    return md["bandas"][banda]["E0"] * md["U"] * np.cos(np.radians(md["sol_cenit"])) / np.pi


def tabla(md):
    """Tabla T -> radiancia de cada banda y cociente R = B12/B11, que baja al subir T."""
    lb = {b: radiancia_banda(T_MALLA, md["bandas"][b]) for b in md["bandas"]}
    return {"T": T_MALLA, **lb, "R": lb["B12"] / lb["B11"]}


def invertir(dl11, dl12, tab, tau=(1.0, 1.0)):
    """Dozier: (ΔL11, ΔL12) emitidos -> (T, p). NaN fuera de 400–2500 K o de 0 < p ≤ 1."""
    e11, e12 = np.asarray(dl11) / tau[0], np.asarray(dl12) / tau[1]
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.where((e11 > 0) & (e12 > 0), e12 / e11, np.nan)
    r_creciente = tab["R"][::-1]
    fuera = ~((r >= r_creciente[0]) & (r <= r_creciente[-1]))
    t = np.interp(np.nan_to_num(r), r_creciente, tab["T"][::-1])
    p = e12 / np.interp(t, tab["T"], tab["B12"])
    fuera |= ~np.isfinite(p) | (p <= 0) | (p > 1)
    return np.where(fuera, np.nan, t), np.where(fuera, np.nan, p)


def frp(t, p, area=AREA_PX):
    """Potencia radiativa del píxel, en W."""
    return p * area * SIGMA * np.asarray(t, dtype=float) ** 4


def frp_una_banda(dl, banda, t, tab, tau=1.0, area=AREA_PX):
    """FRP con una sola banda suponiendo T: p = ΔL / (τ·B(T)). Para cotas cuando la otra satura
    o no ve nada. Decrece con T solo hasta el mínimo de T⁴/B(T), distinto para cada banda."""
    lb = np.interp(t, tab["T"], tab[banda])
    return frp(t, np.asarray(dl) / tau / lb, area)


def frp_minima_una_banda(dl, banda, t_max, tab, tau=1.0):
    """Cota condicional al modelo: mínimo en la malla hasta t_max, no FRP en su extremo."""
    coeficiente = AREA_PX * SIGMA * tab["T"]**4 / tab[banda]
    minima = np.minimum.accumulate(coeficiente)
    return np.asarray(dl) / tau * np.interp(t_max, tab["T"], minima)


def t_desde_cociente(r, tab):
    """T para un cociente R = ΔL12/ΔL11 dado (recortado a la malla). Sirve para cotas."""
    return np.interp(r, tab["R"][::-1], tab["T"][::-1])


def fondo(capas, limpio, tamanos=(7, 11, 15, 21, 31), fraccion_min=0.25, n_min=8):
    """Media y desviación típica locales de los píxeles limpios (sin fuego, válidos).

    Para cada píxel usa la ventana más pequeña con al menos `fraccion_min` de píxeles
    limpios y `n_min` en total, como los algoritmos contextuales de MODIS y SLSTR.
    capas: dict nombre -> array 2D. Devuelve (media, sd, ventana) con media y sd por capa.
    """
    limpio = np.asarray(limpio, dtype=bool).copy()
    for x in capas.values():
        limpio &= np.isfinite(x)
    forma = limpio.shape
    media = {k: np.full(forma, np.nan) for k in capas}
    sd = {k: np.full(forma, np.nan) for k in capas}
    ventana = np.zeros(forma, dtype=np.int16)
    w_limpio = limpio.astype(np.float64)
    pendiente = np.ones(forma, bool)
    for w in tamanos:
        n = ndi.uniform_filter(w_limpio, w, mode="constant") * w * w
        ok = pendiente & (n >= max(n_min, fraccion_min * w * w) - 1e-6)
        if not ok.any():
            continue
        for k, x in capas.items():
            xl = np.where(limpio, x, 0.0).astype(np.float64)
            s1 = ndi.uniform_filter(xl, w, mode="constant") * w * w
            s2 = ndi.uniform_filter(xl * xl, w, mode="constant") * w * w
            m = s1[ok] / n[ok]
            media[k][ok] = m
            sd[k][ok] = np.sqrt(np.maximum(s2[ok] / n[ok] - m * m, 0))
        ventana[ok] = w
        pendiente &= ~ok
    return media, sd, ventana


CATEGORIAS = {
    0: "sin emisión medible",
    1: "Dozier: B11 y B12 válidos",
    2: "B12 saturado, B11 válido",
    3: "B11 saturado",
    4: "solo B12 (B11 en el ruido)",
    5: "B12 saturado, B11 en el ruido",
}


def clasificar(dl11, dl12, sd11, sd12, sat11, sat12, k=3.0):
    """Qué se puede medir en cada píxel de fuego (códigos de CATEGORIAS).

    "Ve" una banda si su exceso sobre el fondo pasa de k desviaciones del fondo."""
    sat11, sat12 = np.asarray(sat11, dtype=bool), np.asarray(sat12, dtype=bool)
    ve11 = dl11 > k * sd11
    ve12 = dl12 > k * sd12
    cat = np.zeros(np.shape(dl11), dtype=np.int8)
    libre = ~sat11 & ~sat12
    cat[libre & ve12 & ve11] = 1
    cat[libre & ve12 & ~ve11] = 4
    cat[~sat11 & sat12 & ve11] = 2
    cat[~sat11 & sat12 & ~ve11] = 5
    cat[sat11] = 3
    return cat
