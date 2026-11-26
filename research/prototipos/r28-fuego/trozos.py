"""R28: los trozos de fuego lejos de EMS de una variante, con su firma medida (bandas.tif de la escena).

Uso, desde backend/:
    uv run python ../research/prototipos/r28-fuego/trozos.py <carpeta del caso> <variante> [incendio] [--escala 20]
Imprime una línea por trozo: px, lon, lat, nivel máximo, y las medias medidas de B04, B8A, B11 y B12, B12/B11.
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import medir_fuego as m  # noqa: E402
from firma import BANDAS  # noqa: E402
from incendios import INCENDIOS  # noqa: E402


def trozos(carpeta, variante, f=None, escala=None):
    from wildfire.inputs import InputFile, load
    scene = load([InputFile(p.name, p.read_bytes()) for p in m.archivos(carpeta)], escala)
    tope = {**m.VARIANTES, **m.BRILLANTE}[variante]
    with (m.brillante(tope) if variante.startswith("u") else m.variante(tope)):
        fire, level = m.detectar_fuego(scene)
    T, crs, shape = m.r09_ref.case_grid(carpeta)
    if f is None:
        lejos = np.ones(shape, bool)
    elif "escenas_dir" in f:
        lejos = m.ems_so.far_from_ems(T, str(crs), shape)
    else:
        m.apuntar_ems(f)
        lejos = m.lejos_r16(f, T, crs, shape)
    caso = json.loads((carpeta / "caso.json").read_text())
    with rasterio.open(m.REPO / caso["escena"] / "bandas.tif") as s:
        arr = s.read().astype(np.float32) / 1e4
    b = {n: arr[i] for i, n in enumerate(BANDAS)}
    lab, n = ndi.label(fire & lejos, m.OCHO)
    to = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    out = []
    for i, sl in enumerate(ndi.find_objects(lab), 1):
        rr, cc = np.nonzero(lab[sl] == i)
        rr, cc = rr + sl[0].start, cc + sl[1].start
        lon, lat = to.transform(*(T * (cc.mean() + 0.5, rr.mean() + 0.5)))
        v = {k: float(np.mean(b[k][rr, cc])) for k in ("B04", "B8A", "B11", "B12")}
        mx = {k: float(np.max(b[k][rr, cc])) for k in ("B12",)}
        emite = bool(np.any(b["B12"][rr, cc] >= 1.4 * b["B11"][rr, cc]))
        out.append(dict(px=len(rr), lon=round(lon, 5), lat=round(lat, 5), nivel=int(level[rr, cc].max()),
                        **{k: round(x, 3) for k, x in v.items()}, b12_max=round(mx["B12"], 3), emite=emite,
                        scl=int(np.bincount(arr[7][rr, cc].astype(int) if False else
                                            (arr[7][rr, cc] * 1e4).astype(int)).argmax())))
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("carpeta", type=Path)
    p.add_argument("variante")
    p.add_argument("incendio", nargs="?")
    p.add_argument("--escala", type=float)
    a = p.parse_args()
    f = next((x for x in INCENDIOS if x["id"] == a.incendio), None)
    for t in sorted(trozos(a.carpeta, a.variante, f, a.escala), key=lambda t: -t["px"]):
        print(t)


if __name__ == "__main__":
    main()
