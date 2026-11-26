"""R19: rasgos del escenario 1 (B02, B03, B04, B8A y B12; sin B11) por píxel y por trozo.

Funciones puras sobre arrays de reflectancia, sin E/S: las usan separar.py y regla.py.
"""

import numpy as np
from scipy import ndimage as ndi

EIGHT = np.ones((3, 3), bool)


def nd(a, b):
    a, b = np.asarray(a, np.float32), np.asarray(b, np.float32)
    return np.divide(a - b, a + b, out=np.zeros_like(a), where=(a + b) > 0)


def bai(b04, b8a):
    """BAI de Chuvieco et al. (2002): cuanto más cerca del punto del carbón (rojo 0,1; NIR 0,06), más alto."""
    b04, b8a = np.asarray(b04, np.float32), np.asarray(b8a, np.float32)
    return 1 / np.maximum((0.1 - b04) ** 2 + (0.06 - b8a) ** 2, 1e-6)


def por_pixel(d):
    """Rasgos por píxel de un dict con B02, B03, B04, B8A, B12 y, si los hay, los del entorno (ent_*)."""
    f = {k: np.asarray(d[k], np.float32) for k in ("B02", "B03", "B04", "B8A", "B12")}
    V = (f["B02"] + f["B03"] + f["B04"]) / 3
    out = dict(f)
    out.update(
        V=V,
        nbr=nd(f["B8A"], f["B12"]),
        ndvi=nd(f["B8A"], f["B04"]),
        bai=np.log10(bai(f["B04"], f["B8A"])),
        rojo=nd(f["B04"], f["B02"]),  # suelo rojizo frente a carbón gris
        swir_vis=nd(f["B12"], V),  # suelo desnudo: B12 muy por encima del visible
        nir_vis=nd(f["B8A"], V),
    )
    if "ent_V" in d:
        out.update(
            dV=V - np.asarray(d["ent_V"], np.float32),
            dnbr=out["nbr"] - np.asarray(d["ent_nbr"], np.float32),
            dB8A=f["B8A"] - np.asarray(d["ent_B8A"], np.float32),
            dB12=f["B12"] - np.asarray(d["ent_B12"], np.float32),
            tex=np.asarray(d["tex_V"], np.float32),
        )
    return out


def trozos(mask):
    """Etiquetas de los trozos (8 vecinos) de una máscara; 0 es el fondo."""
    lab, n = ndi.label(mask, EIGHT)
    return lab, n


def mediana_por_grupo(g, v, n):
    """Mediana de v por grupo g (0..n-1) sobre listas de píxeles, sin imágenes enteras."""
    v = np.asarray(v, np.float64)
    o = np.lexsort((v, g))
    gs, vs = g[o], v[o]
    ini = np.searchsorted(gs, np.arange(n))
    fin = np.searchsorted(gs, np.arange(n), side="right")
    lo, hi = ini + (fin - ini - 1) // 2, ini + (fin - ini) // 2
    ok = fin > ini
    out = np.full(n, np.nan)
    out[ok] = (vs[lo[ok]] + vs[hi[ok]]) / 2
    return out
