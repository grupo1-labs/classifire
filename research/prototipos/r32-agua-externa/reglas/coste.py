"""R32, reglas: lo que cuesta leer la zona guardada de Ávila-Madrid y preparar los ganchos, en una rejilla del tamaño
del par oficial (9930×6141 a 10 m) y en una de 3864×2564 con la misma extensión, con un fuego activo de 1 km².

Uso, desde backend/: uv run python ../research/prototipos/r32-agua-externa/reglas/coste.py
"""
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from rasterio.transform import Affine

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import candidatas as C  # noqa: E402

SITIO = "oficial-avila-madrid"
X0, Y0 = 360000.0, 4495000.0  # EPSG:32630, esquina NO aproximada de la Sierra Oeste a Barajas (supuesto, no la del par)
LEER = {
    "gsw": lambda c: C.fg.mascara("gsw_max_extent", c.crs, c.T, c.forma, sitio=SITIO),
    "osm": lambda c: C.fg.mascara("osm", c.crs, c.T, c.forma, sitio=SITIO),
    "s2": lambda c: C.fc.mascara(f"{SITIO}/s2_agua_max", c.crs, c.T, c.forma),
    "mdt": lambda c: C.fc.mascara(f"{SITIO}/mdt_vaso", c.crs, c.T, c.forma),
}
for ancho, alto in ((9930, 6141), (3864, 2564)):
    px = 99300.0 / ancho
    caso = SimpleNamespace(crs="EPSG:32630", T=Affine(px, 0, X0, 0, -px, Y0), forma=(alto, ancho))
    fuego = np.zeros(caso.forma, bool)
    lado = round(1000 / px)
    fuego[alto // 2:alto // 2 + lado, ancho // 2:ancho // 2 + lado] = True
    for nombre, leer in LEER.items():
        t = time.perf_counter()
        z = leer(caso)
        t1 = time.perf_counter()
        g = C.ganchos_quitar_rapido(z, caso)
        m = g["quitar_pixel"]({"scale_m": 60.0, "fire": fuego}, None)
        t2 = time.perf_counter()
        print(f"{ancho}x{alto} {nombre}: leer {t1 - t:.2f} s, ganchos {t2 - t1:.2f} s; zona {z.sum() * px * px / 1e4:.0f} ha,"
              f" quita en {m.sum() * px * px / 1e4:.0f} ha", flush=True)
