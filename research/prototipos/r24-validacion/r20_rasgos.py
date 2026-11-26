"""R20: rasgos por trozo del área quemada, solo con lo que trae la escena (las dos imágenes) y lo que ya
sale del análisis (la máscara de área quemada, su nivel y el fuego activo).

Es puro: numpy y scipy, sin archivos ni EMS. Lo usan `tabla.py` (para aprender) y `regla.py` (para
decidir), así que lo que se mide es exactamente lo que la regla ve.

Un **trozo** es una componente 8-conexa de la máscara de área quemada que devuelve el análisis (después
del cierre de 40 m), como los trozos que cuenta el sondeo del 14 oct.
"""

import numpy as np
from scipy import ndimage as ndi

EIGHT = np.ones((3, 3), bool)
RING_M = 60  # anillo exterior: 3 px a 20 m, 1 px a 60 m
HIGH = 3  # LEVEL_CODES["high"], «probable»
NO_FIRE_M = 1e6  # distancia al fuego cuando no hay fuego activo


def nd(a, b):
    s = a + b
    return np.divide(a - b, s, out=np.zeros_like(s), where=s > 0)


def bai(b04, b8a):
    """BAI de Chuvieco et al. (2002), como `burned_area._components`."""
    return 1 / np.maximum((0.1 - b04) ** 2 + (0.06 - b8a) ** 2, 1e-6)


def _mean(values, lab, n, where=None):
    """Media por trozo (1..n) de `values` en los píxeles con `lab` > 0 (y `where`)."""
    m = lab > 0 if where is None else (lab > 0) & where
    cnt = np.bincount(lab[m], minlength=n + 1)[1:]
    s = np.bincount(lab[m], weights=values[m], minlength=n + 1)[1:]
    return np.divide(s, cnt, out=np.full(n, np.nan), where=cnt > 0), cnt


def _quantile(values, lab, n, q):
    """Cuantil q por trozo, sin recorrer los trozos uno a uno."""
    m = lab > 0
    v, l = values[m], lab[m]
    order = np.lexsort((v, l))
    v, l = v[order], l[order]
    cnt = np.bincount(l, minlength=n + 1)[1:]
    start = np.concatenate(([0], np.cumsum(cnt)[:-1]))
    idx = start + np.floor(q * (cnt - 1)).astype(int)
    return v[np.minimum(idx, len(v) - 1)]


def label(mask):
    lab, n = ndi.label(mask, EIGHT)
    return lab.astype(np.int32), int(n)


def rasgos(mask, level, fire, bands, valid, scale_m, gap=None, lab=None, n=None):
    """Un diccionario de arrays, uno por rasgo, de largo n (un valor por trozo, del 1 al n).

    - `mask`, `level`: la máscara y el nivel del área quemada del análisis.
    - `fire`: la máscara del fuego activo.
    - `bands`: reflectancia por banda (B02, B03, B04, B8A, B12) en la malla de la máscara.
    - `scale_m`: metros por píxel (la de los filtros).
    - `gap`: lo que añade el cierre (`reason_masks["gap_filled"]`), si se tiene.
    """
    if lab is None:
        lab, n = label(mask)
    f = {}
    if n == 0:
        return lab, n, f
    b02, b03, b04, b8a, b12 = (np.asarray(bands[k], np.float32) for k in ("B02", "B03", "B04", "B8A", "B12"))
    v = (b02 + b03 + b04) / 3
    nbr = nd(b8a, b12)
    ndvi = nd(b8a, b04)
    px_ha = scale_m**2 / 1e4
    sizes = np.bincount(lab.ravel(), minlength=n + 1)[1:]
    f["n_px"] = sizes.astype(float)
    f["area_ha"] = sizes * px_ha
    f["frac_high"] = _mean((level == HIGH).astype(float), lab, n)[0]
    f["nbr_mean"] = _mean(nbr, lab, n)[0]
    f["nbr_p10"] = _quantile(nbr, lab, n, 0.1)
    f["nbr_p50"] = _quantile(nbr, lab, n, 0.5)
    f["nbr_std"] = np.sqrt(np.maximum(_mean(nbr**2, lab, n)[0] - f["nbr_mean"] ** 2, 0))
    f["v_mean"] = _mean(v, lab, n)[0]
    f["v_std"] = np.sqrt(np.maximum(_mean(v**2, lab, n)[0] - f["v_mean"] ** 2, 0))
    f["b04_mean"] = _mean(b04, lab, n)[0]
    f["b8a_mean"] = _mean(b8a, lab, n)[0]
    f["b12_mean"] = _mean(b12, lab, n)[0]
    f["ndvi_mean"] = _mean(ndvi, lab, n)[0]
    f["redblue_mean"] = _mean(nd(b04, b02), lab, n)[0]

    # Anillo exterior: los píxeles válidos sin quemar a ≤ 60 m, del trozo más cercano.
    r = max(1, round(RING_M / scale_m))
    dist, (ri, ci) = ndi.distance_transform_edt(lab == 0, return_indices=True)
    ring_lab = np.where((lab == 0) & valid & (dist <= r), lab[ri, ci], 0)
    for name, x in (("nbr", nbr), ("v", v), ("b8a", b8a), ("b12", b12), ("ndvi", ndvi)):
        f[f"ring_{name}"], ring_n = _mean(x, ring_lab, n)
    f["ring_n"] = ring_n.astype(float)
    f["d_nbr"] = f["ring_nbr"] - f["nbr_mean"]  # > 0: el trozo es más quemado que su entorno
    f["d_v"] = f["v_mean"] - f["ring_v"]  # < 0: más oscuro que su entorno (carbón)
    f["d_b8a"] = f["b8a_mean"] - f["ring_b8a"]
    f["d_b12"] = f["b12_mean"] - f["ring_b12"]
    f["d_ndvi"] = f["ndvi_mean"] - f["ring_ndvi"]

    # Carbón: BAI frente al de los trozos con fuego (o el mayor, sin fuego), como `componente_sin_carbon`.
    b = bai(b04, b8a)
    on_fire = np.zeros(n + 1, bool)
    on_fire[lab[fire & (lab > 0)]] = True
    on_fire = on_fire[1:]
    biggest = int(np.argmax(sizes)) + 1
    ref = np.isin(lab, 1 + np.flatnonzero(on_fire)) if on_fire.any() else lab == biggest
    f["char_frac"] = _mean((b >= 0.3 * np.median(b[ref])).astype(float), lab, n)[0]
    f["bai_mean"] = _mean(b, lab, n)[0]
    f["dark_frac"] = _mean(((v < 0.06) & (b8a < 0.15)).astype(float), lab, n)[0]
    f["touches_fire"] = on_fire.astype(float)
    f["gap_frac"] = _mean(gap.astype(float), lab, n)[0] if gap is not None else np.zeros(n)

    # Distancias (m): al fuego activo y al trozo mayor.
    if fire.any():
        dfire = ndi.distance_transform_edt(~fire) * scale_m
        f["dist_fire_m"] = ndi.minimum(dfire, lab, np.arange(1, n + 1))
    else:
        f["dist_fire_m"] = np.full(n, NO_FIRE_M)
    dmain = ndi.distance_transform_edt(lab != biggest) * scale_m
    f["dist_main_m"] = ndi.minimum(dmain, lab, np.arange(1, n + 1))
    f["rel_size"] = sizes / sizes.max()

    # Forma: compacidad 4πA/P² con el perímetro en aristas de píxel (1 px aislado: 0,785).
    per = np.zeros(n + 1)
    padded = np.pad(lab, 1)
    inner = padded[1:-1, 1:-1]
    for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        nb = padded[1 + dy : padded.shape[0] - 1 + dy, 1 + dx : padded.shape[1] - 1 + dx]
        edge = (inner > 0) & (nb != inner)
        per += np.bincount(inner[edge], minlength=n + 1)
    f["perim_px"] = per[1:]
    f["compact"] = 4 * np.pi * sizes / np.maximum(per[1:], 1) ** 2
    return lab, n, f
