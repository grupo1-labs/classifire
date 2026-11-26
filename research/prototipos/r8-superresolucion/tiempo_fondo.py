# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "rasterio>=1.4", "pillow>=10", "shapely>=2", "pyproj", "scikit-image",
#                 "matplotlib"]
# ///
"""R08: cuánto cuesta en la escena entera (3864×2564 a 20 m) el fondo de vecinos de R03 solo con el SWIR y el
predictor híbrido (vecinos + anomalía de las bandas de 10 m agregadas, con pendientes por teselas).

Uso (desde la raíz del repo):
    uv run research/prototipos/r8-superresolucion/tiempo_fondo.py    # ~1 min
"""

import json
import time

import numpy as np
from scipy import ndimage as ndi

import comprobar_consulta as ca


def medir(paso, repeticiones=3):
    s = []
    for _ in range(repeticiones):
        t0 = time.perf_counter()
        paso()
        s.append(time.perf_counter() - t0)
    return round(float(np.median(s)), 2)


def main():
    d = ca.leer()
    boa, toa = d["boa"], d["toa"]
    fuego = ca.an.regla_fuego_con_saturados(boa["B12"], boa["B8A"], d["sat"]["B12"]) & d["valido"]
    limpio = d["valido"] & ~ndi.binary_dilation(fuego, iterations=2) & (d["scl"] != 6)
    xs = np.stack([boa[b] for b in ca.VNIR], -1)
    ys = np.stack([toa[b] for b in ca.SWIR], -1)

    def hibrido():
        media, _, _ = ca.it.fondo({**{b: toa[b] for b in ca.SWIR}, **{b: boa[b] for b in ca.VNIR}}, limpio)
        mx = np.stack([media[b] for b in ca.VNIR], -1)
        my = np.stack([media[b] for b in ca.SWIR], -1)
        return ca.predecir(xs, ys, limpio & np.isin(d["scl"], (4, 5)), fuego, mx, my)

    t = {"fondo_vecinos_swir_s": medir(lambda: ca.it.fondo({b: toa[b] for b in ca.SWIR}, limpio)),
         "hibrido_s": medir(hibrido), "px_20m": int(fuego.size), "px_fuego": int(fuego.sum())}
    print(json.dumps(t))
    (ca.AQUI / "tiempo_fondo.json").write_text(json.dumps(t, indent=1))


if __name__ == "__main__":
    main()
