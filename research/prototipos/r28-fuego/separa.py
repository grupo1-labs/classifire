"""R28: qué umbral de B8A separa las llamas del resto cuando B12 llega al tope del render lineal (ρ ≥ 0,4).

En la reflectancia medida de `bandas.tif` (el render lineal es eso cuantizado a 8 bits y recortado a 0,4),
para cada umbral t cuenta:
- llamas: los puntos de EMS con algún píxel B12 ≥ 0,4 y B8A ≤ t a 40 m o menos (R16, día del incendio);
- lejos: píxeles y trozos (8-conexos) con B12 ≥ 0,4 y B8A ≤ t a más de 100 m de todo el quemado de EMS
  (R16, Sierra Oeste con todo EMSR900), en los controles de R16 y en las trampas de R22 (julio y agosto).

Uso, desde backend/:
    uv run python ../research/prototipos/r28-fuego/separa.py [-o separa.json]
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import rasterio
import shapely
from pyproj import Transformer
from rasterio.features import rasterize
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[2]
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(REPO / "backend"))
from firma import BANDAS, llamas  # noqa: E402
from incendios import DATOS, INCENDIOS, escena  # noqa: E402

UMBRALES = (0.10, 0.15, 0.20, 0.25, 0.30)
TOPE_LINEAL = 0.4
OCHO = np.ones((3, 3), bool)


def leer(ruta):
    with rasterio.open(ruta) as s:
        arr = s.read().astype(np.float32)
        return {n: arr[i] / 1e4 for i, n in enumerate(BANDAS)}, s.transform, s.crs, arr[6] > 0


def ems_quemado(f, T, crs, shape):
    import re
    base = Path(f.get("ems_dir", DATOS / "ems" / f["ems"]))
    to = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
    geoms = []
    carpetas = [base / p for p in f["productos"]] if "ems_dir" not in f else sorted(base.glob("*_DEL_*"))
    for c in carpetas:
        for capa in ("observedEventA", "notAnalysedA"):
            fs = sorted(c.rglob(f"*_{capa}_v*.json"), key=lambda q: int(re.search(r"_v(\d+)\.json$", q.name).group(1)))
            if fs:
                for x in json.loads(fs[-1].read_text())["features"]:
                    if x.get("geometry"):
                        g = shapely.geometry.shape(x["geometry"])
                        geoms.append(shapely.transform(g, lambda xy: np.column_stack(to.transform(xy[:, 0], xy[:, 1]))))
    if not geoms:
        return np.zeros(shape, bool)
    return rasterize(geoms, shape, transform=T, all_touched=True, dtype="uint8").astype(bool)


def lejos_de(m, T, metros=100):
    if not m.any():
        return np.ones(m.shape, bool)
    return ndi.distance_transform_edt(~m, sampling=(abs(T.e), abs(T.a))) > metros


def contar(b, valido, zona):
    out = {}
    for t in UMBRALES:
        s = valido & zona & (b["B12"] >= TOPE_LINEAL) & (b["B8A"] <= t)
        lab, n = ndi.label(s, OCHO)
        tam = np.bincount(lab.ravel())[1:]
        out[f"{t:.2f}"] = dict(px=int(s.sum()), trozos=int(n), trozos_2px=int((tam >= 2).sum()))
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-o", type=Path, default=AQUI / "resultados/separa.json")
    a = p.parse_args()
    res = []
    for f in INCENDIOS:
        for dia in ("evento", "control"):
            e = escena(f, dia)
            b, T, crs, valido = leer(e / "bandas.tif")
            zona = lejos_de(ems_quemado(f, T, crs, valido.shape), T)
            fila = dict(grupo="r16" if "escenas_dir" not in f else "sierra-oeste", sitio=f["id"], dia=dia,
                        escena=e.name, lejos=contar(b, valido, zona))
            if dia == "evento":
                pts = llamas(f)
                to = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
                H, W = valido.shape
                fila["llamas"] = {}
                for t in UMBRALES:
                    s = (b["B12"] >= TOPE_LINEAL) & (b["B8A"] <= t)
                    cerca = ndi.binary_dilation(s, np.ones((5, 5), bool))
                    n = 0
                    for lon, lat in pts:
                        c, r = ~T * to.transform(lon, lat)
                        n += int(0 <= r < H and 0 <= c < W and cerca[int(r), int(c)])
                    fila["llamas"][f"{t:.2f}"] = n
                fila["n_llamas"] = len(pts)
            res.append(fila)
            print(fila["sitio"], dia, fila.get("llamas"), {k: v["trozos_2px"] for k, v in fila["lejos"].items()}, flush=True)
    for conjunto in ("casos", "casos-julio"):
        for c in sorted((REPO / "data/external/r22-trampas" / conjunto).glob("*/bandas/bandas.tif")):
            b, T, crs, valido = leer(c)
            fila = dict(grupo=f"r22-{conjunto}", sitio=c.parents[1].name, dia="trampa",
                        lejos=contar(b, valido, np.ones(valido.shape, bool)))
            res.append(fila)
            print(fila["grupo"], fila["sitio"], {k: v["trozos_2px"] for k, v in fila["lejos"].items()}, flush=True)
    a.o.write_text(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
