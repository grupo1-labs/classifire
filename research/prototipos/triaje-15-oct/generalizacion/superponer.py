"""Dibuja sobre la True Color oficial los contornos de EMS (observedEventA) y de EFFIS, con la georreferencia
del registro (registro-*.json), y mide el área de EMS que cae dentro de la imagen.

Uso: superponer.py <registro.json> <salida.png> <geojson>...   (magenta, cian, amarillo, en ese orden)
"""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from rasterio.warp import transform as reproject_points
from shapely.geometry import shape

RETO = Path("data/reto")
reg = json.loads(Path(sys.argv[1]).read_text())
out = sys.argv[2]
colores = [(255, 0, 255), (0, 255, 255), (255, 255, 0)]
a, b, c, d, e, f = reg["transform"]
inv = np.linalg.inv(np.array([[a, b, c], [d, e, f], [0, 0, 1]]))
im = Image.open(next((RETO / reg["zona"]).glob("*True_color.jpg"))).convert("RGB")
k = 1600 / max(im.size)
im = im.resize((round(im.size[0] * k), round(im.size[1] * k)))
dr = ImageDraw.Draw(im)
for i, gj in enumerate(sys.argv[3:]):
    n = 0
    for ft in json.loads(Path(gj).read_text())["features"]:
        g = shape(ft["geometry"])
        polys = [g] if g.geom_type == "Polygon" else list(getattr(g, "geoms", []))
        for p in polys:
            if p.geom_type != "Polygon":
                continue
            xs, ys = np.asarray(p.exterior.xy)
            X, Y = reproject_points("EPSG:4326", reg["crs"], xs.tolist(), ys.tolist())
            P = inv @ np.vstack([X, Y, np.ones(len(X))])
            dr.line(list(zip(P[0] * k, P[1] * k)), fill=colores[i], width=2)
            n += 1
    print(Path(gj).name, n, "polígonos")
im.save(out)
print(out, im.size)
