"""R28, paso 2: la firma de las llamas de EMS en las bandas medidas y en cada render.

Por cada punto «Active Flames» de EMS, en la malla de 20 m de `bandas.tif` (la reflectancia L2A), toma el
píxel con más B12 a 40 m o menos (la tolerancia de la métrica de F1) y apunta su B12, B11, B8A y B04 y los DN
de ese píxel en la SWIR de `png-lineal` y `cb-por-defecto`. Dice además qué condición de la regla de R01 se
cumple en la reflectancia medida y cuál en la que devuelve la inversa del render lineal (B12 recortado a 0,4).

Uso, desde backend/:
    uv run python ../research/prototipos/r28-fuego/firma.py [-o firma.csv]
"""

import argparse
import csv
import sys
from pathlib import Path

import numpy as np
import rasterio
import shapely
from PIL import Image
from pyproj import Transformer

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from incendios import DATOS, INCENDIOS, casos, escena  # noqa: E402

BANDAS = ("B02", "B03", "B04", "B08", "B8A", "B11", "B12", "SCL")
RADIO_PX = 2  # 40 m a 20 m


def llamas(f):
    """Los puntos de llamas de EMS de los productos del incendio, en lon/lat."""
    import json
    import re
    base = Path(f.get("ems_dir", DATOS / "ems" / f["ems"]))
    pts = []
    for p in f["productos"]:
        fs = sorted((base / p).rglob("*_observedEventP_v*.json"),
                    key=lambda q: int(re.search(r"_v(\d+)\.json$", q.name).group(1)))
        if fs:
            for x in json.loads(fs[-1].read_text())["features"]:
                if x.get("geometry"):
                    g = shapely.geometry.shape(x["geometry"])
                    pts += [(q.x, q.y) for q in getattr(g, "geoms", [g])]
    return pts


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-o", type=Path, default=AQUI / "firma.csv")
    a = p.parse_args()
    filas = []
    for f in INCENDIOS:
        pts = llamas(f)
        if not pts:
            continue
        e = escena(f, "evento")
        with rasterio.open(e / "bandas.tif") as s:
            arr = s.read().astype(np.float32)
            T, crs = s.transform, s.crs
        b = {n: arr[i] / 1e4 for i, n in enumerate(BANDAS)}
        dn = {}
        for caso in ("png-lineal", "cb-por-defecto"):
            im = np.asarray(Image.open(casos(f, "evento") / caso / "swir.png").convert("RGB"))
            if im.shape[:2] != arr.shape[1:]:
                print("malla distinta", f["id"], caso, im.shape, arr.shape)
            dn[caso] = im
        to = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
        H, W = arr.shape[1:]
        for lon, lat in pts:
            x, y = to.transform(lon, lat)
            c, r = ~T * (x, y)
            r, c = int(r), int(c)
            if not (0 <= r < H and 0 <= c < W):
                filas.append(dict(incendio=f["id"], lon=lon, lat=lat, fuera=1))
                continue
            sl = (slice(max(r - RADIO_PX, 0), r + RADIO_PX + 1), slice(max(c - RADIO_PX, 0), c + RADIO_PX + 1))
            v = b["B12"][sl]
            i = np.unravel_index(np.argmax(v), v.shape)
            rr, cc = sl[0].start + i[0], sl[1].start + i[1]
            px = {n: float(b[n][rr, cc]) for n in ("B04", "B8A", "B11", "B12")}
            ventana = {n: b[n][sl] for n in ("B8A", "B11", "B12")}
            semilla = (ventana["B12"] >= 0.35) & (ventana["B12"] >= 4 * ventana["B8A"])
            b12_lin = np.minimum(ventana["B12"], 0.4)  # lo que da la inversa del render lineal (255 = 0,4)
            semilla_lin = (b12_lin >= 0.35) & (b12_lin >= 4 * ventana["B8A"])
            emite = ventana["B12"] >= 1.4 * ventana["B11"]
            filas.append(dict(
                incendio=f["id"], lon=round(lon, 5), lat=round(lat, 5), fuera=0,
                **{k: round(v, 4) for k, v in px.items()},
                ratio_12_8a=round(px["B12"] / max(px["B8A"], 1e-4), 2),
                ratio_12_11=round(px["B12"] / max(px["B11"], 1e-4), 2),
                semilla_medida=int(semilla.any()), semilla_lineal=int(semilla_lin.any()),
                emite=int(emite.any()), scl=int(b["SCL"][rr, cc]),
                lin_r=int(dn["png-lineal"][rr, cc, 0]), lin_g=int(dn["png-lineal"][rr, cc, 1]),
                cb_r=int(dn["cb-por-defecto"][rr, cc, 0]), cb_g=int(dn["cb-por-defecto"][rr, cc, 1])))
    claves = sorted({k for x in filas for k in x}, key=lambda k: list(filas[0]).index(k) if k in filas[0] else 99)
    with a.o.open("w", newline="") as fh:
        w = csv.DictWriter(fh, claves)
        w.writeheader()
        w.writerows(filas)
    # Resumen por incendio
    import collections
    g = collections.defaultdict(list)
    for x in filas:
        if not x["fuera"]:
            g[x["incendio"]].append(x)
    print(f"{'incendio':20} n  B12≥.35 semMed semLin emite  med(B12) med(B8A) med(12/8A) lin_r=255 cb_r=255")
    for k, xs in g.items():
        m = lambda c: np.median([x[c] for x in xs])  # noqa: E731
        s = lambda c: sum(x[c] for x in xs)  # noqa: E731
        print(f"{k:20} {len(xs):3} {sum(x['B12'] >= .35 for x in xs):4} {s('semilla_medida'):6} "
              f"{s('semilla_lineal'):6} {s('emite'):5}  {m('B12'):.3f}   {m('B8A'):.3f}    {m('ratio_12_8a'):5.2f}"
              f"    {sum(x['lin_r'] == 255 for x in xs):4}    {sum(x['cb_r'] == 255 for x in xs):4}")


if __name__ == "__main__":
    main()
