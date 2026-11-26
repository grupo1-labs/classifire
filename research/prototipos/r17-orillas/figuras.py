"""Miniaturas para el entregable: un recorte de la SWIR con el contorno de lo marcado por la cadena de hoy
(magenta) y lo que quita la regla (cian relleno). Uso: figuras.py <fecha> <lat> <lon> <regla> [entrada]."""
import sys

import comun
import medir
import numpy as np
from PIL import Image
from pyproj import Transformer
from scipy import ndimage as ndi

fecha, lat, lon, regla = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
entrada = sys.argv[5] if len(sys.argv) > 5 else "png-lineal"
c = comun.cargar(fecha, entrada)
base = comun.cadena(c.scene, c.fire)
g = medir.REGLAS[regla]
q = comun.cadena(c.scene, c.fire, **(g() if callable(g) else g))
x, y = ~c.T * Transformer.from_crs("EPSG:4326", c.crs, always_xy=True).transform(lon, lat)
h, w = 200, 300
y0, x0 = max(int(y) - h // 2, 0), max(int(x) - w // 2, 0)
sl = (slice(y0, y0 + h), slice(x0, x0 + w))
ext = "jpg" if (c.folder / "swir.jpg").exists() else "png"
out = comun.AQUI / "figuras"
out.mkdir(exist_ok=True)
for nombre in ("swir", "true_color"):
    img = np.array(Image.open(c.folder / f"{nombre}.{ext}").convert("RGB"))[sl].copy()
    b = base[sl]
    img[b & ~ndi.binary_erosion(b)] = (255, 0, 255)
    img[(b & ~q[sl])] = (0, 255, 255)
    img[c.fire[sl]] = (255, 255, 0)
    f = out / f"{fecha}-{regla}-{nombre}.png"
    Image.fromarray(img).resize((w * 2, h * 2), Image.NEAREST).save(f, optimize=True)
    print(f, f.stat().st_size // 1024, "KB")
