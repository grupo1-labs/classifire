"""R33, clasificador: los rasgos por píxel, solo con lo que da el escenario 1.

Entran las bandas que ve el gancho `quitar_pixel` de `comun.cadena` (B02, B03, B04, B8A y B12 tras la carga de las
dos imágenes de 8 bits, y su NBR), el agua propia (B8A < 0,08, B12 < 0,07, NBR > -0,2: la de R17 sin el filtro de
área) y lo marcado antes de los trozos (`q`). Los radios van en PÍXELES, no en metros: sin escala, la app no sabe
los metros; el modelo se entrena a 10 m y a 20 m para que sirva en las dos.

    from rasgos import NOMBRES, rasgos
    X = rasgos(bandas, q, donde)      # (n, len(NOMBRES)) float32 de los píxeles de la máscara `donde`
"""
import numpy as np
from scipy import ndimage as ndi

AGUA_B8A, AGUA_B12, NBR_AGUA_MIN = 0.08, 0.07, -0.2  # r17-orillas/reglas.py y r29 reglas_v2.py
RADIOS = (2, 6, 18)  # píxeles: 20–40, 60–120 y 180–360 m a 10 y 20 m
D_MAX = 200.0  # la distancia al agua propia se recorta aquí (px)

NOMBRES = (["B02", "B03", "B04", "B8A", "B12", "nbr", "ndwi", "ndvi", "brillo", "d_agua"]
           + [f"{n}_r{r}" for r in RADIOS for n in ("b8a_media", "b12_media", "b12_desv", "agua_frac", "q_frac")]
           + ["nbr_media_r6", "ndwi_media_r6"])


def _media(x, r):
    return ndi.uniform_filter(x, size=2 * r + 1, mode="nearest")


def _nd(a, b):
    s = a + b
    return np.divide(a - b, s, out=np.zeros_like(s), where=s > 0)


def agua_propia(b):
    return b["valid"] & (b["B8A"] < AGUA_B8A) & (b["B12"] < AGUA_B12) & (b["nbr"] > NBR_AGUA_MIN)


def rasgos(b, q, donde, agua=None):
    """Los rasgos de los píxeles `donde`. `b` = el dict `bandas` de `comun.cadena`; `q` = lo marcado antes de los
    trozos. Los filtros de vecindad se calculan sobre la imagen entera (lo caro) y se leen solo en `donde`."""
    f32 = {k: np.asarray(b[k], np.float32) for k in ("B02", "B03", "B04", "B8A", "B12", "nbr")}
    agua = agua_propia(b) if agua is None else agua
    d = (np.minimum(ndi.distance_transform_edt(~agua), D_MAX) if agua.any()
         else np.full(agua.shape, D_MAX)).astype(np.float32)
    ndwi = _nd(f32["B03"], f32["B8A"])
    ndvi = _nd(f32["B8A"], f32["B04"])
    cols = [f32[k][donde] for k in ("B02", "B03", "B04", "B8A", "B12", "nbr")]
    cols += [ndwi[donde], ndvi[donde], ((f32["B02"] + f32["B03"] + f32["B04"]) / 3)[donde], np.log1p(d[donde])]
    aguaf, qf = agua.astype(np.float32), np.asarray(q, np.float32)
    b12sq = f32["B12"] ** 2
    for r in RADIOS:
        m12 = _media(f32["B12"], r)
        cols += [_media(f32["B8A"], r)[donde], m12[donde],
                 np.sqrt(np.maximum(_media(b12sq, r) - m12 ** 2, 0))[donde],
                 _media(aguaf, r)[donde], _media(qf, r)[donde]]
    cols += [_media(f32["nbr"], 6)[donde], _media(ndwi, 6)[donde]]
    return np.column_stack(cols).astype(np.float32)


if __name__ == "__main__":  # comprobación mínima: forma y que el agua se ve
    rng = np.random.default_rng(0)
    h, w = 60, 80
    b = {k: rng.uniform(0.1, 0.3, (h, w)).astype(np.float32) for k in ("B02", "B03", "B04", "B8A", "B12")}
    b["B8A"][:, :20] = 0.03
    b["B12"][:, :20] = 0.02
    b["nbr"] = _nd(b["B8A"], b["B12"])
    b["valid"] = np.ones((h, w), bool)
    q = np.zeros((h, w), bool)
    q[:, 20:23] = True
    X = rasgos(b, q, q)
    assert X.shape == (q.sum(), len(NOMBRES)), X.shape
    i = NOMBRES.index("d_agua")
    assert np.allclose(X[:, i].min(), np.log1p(1)), X[:, i].min()
    print("rasgos: ok", X.shape)
