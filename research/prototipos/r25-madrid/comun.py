"""Lo que comparten los scripts de R25: rutas, los incendios de incendios.json y su referencia (EFFIS o EMS)
rasterizada en la malla de una escena."""

import json
import math
from functools import cache
from pathlib import Path

import numpy as np
import shapely
from pyproj import Transformer
from rasterio.features import rasterize
from rasterio.transform import Affine
from shapely.geometry import shape

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[2]
DATOS = REPO / "data/external/r25-madrid"
MARGEN_GRADOS = (0.04, 0.03)  # ~3,4 km en lon y lat a 40° N
WORLDCOVER = ("https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
              "ESA_WorldCover_10m_2021_v200_{ns}{lat:02d}{ew}{lon:03d}_Map.tif")  # R05, auxiliares.py
CLASES_WC = {0: "sin dato", 10: "arbolado", 20: "matorral", 30: "pasto", 40: "cultivo", 50: "urbano",
             60: "suelo desnudo", 70: "nieve", 80: "agua", 90: "humedal", 95: "manglar", 100: "musgo"}
EMS_ACTIVACIONES = {"EMSR900": REPO / "data/external/ems-emsr900", "EMSR898": DATOS / "ems-emsr898"}


def incendios(con_reservas=False, lista=AQUI / "incendios.json"):
    todos = json.loads(Path(lista).read_text())["incendios"]
    return [i for i in todos if con_reservas or not i.get("reserva")]


@cache
def effis_todos():
    """Todas las áreas quemadas de EFFIS de las cinco provincias (2000–2026), con su geometría en CRS84."""
    vistos, out = set(), []
    for p in sorted(DATOS.glob("effis/effis-*.json")):
        for a in json.loads(p.read_text())["results"]:
            if a["id"] not in vistos:
                vistos.add(a["id"])
                out.append({**a, "geom": shape(a["shape"])})
    return out


def caja(inc):
    """Caja del incendio (oeste, sur, este, norte): la de sus polígonos de EFFIS, con margen."""
    cajas = [a["bbox"] for a in effis_todos() if a["id"] in inc["effis"]]
    o, s = min(c[0] for c in cajas), min(c[1] for c in cajas)
    e, n = max(c[2] for c in cajas), max(c[3] for c in cajas)
    return [round(o - MARGEN_GRADOS[0], 3), round(s - MARGEN_GRADOS[1], 3), round(e + MARGEN_GRADOS[0], 3),
            round(n + MARGEN_GRADOS[1], 3)]


def a_malla(geoms, T, crs, forma, todos_tocados=False):
    """Polígonos en CRS84 rasterizados en la malla (regla del centro o todos los tocados)."""
    if not geoms:
        return np.zeros(forma, bool)
    to = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
    gs = [shapely.transform(g, lambda xy: np.column_stack(to.transform(xy[:, 0], xy[:, 1]))) for g in geoms]
    return rasterize(gs, forma, transform=T, all_touched=todos_tocados, dtype="uint8").astype(bool)


def fraccion(geoms, T, crs, forma):
    """Fracción de cada píxel dentro de los polígonos: rasterizados a ≤ 5 m y agregados, como r09_ref."""
    px = math.hypot(T.a, T.d)
    k = math.ceil(px / 5)
    to = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
    gs = [shapely.transform(g, lambda xy: np.column_stack(to.transform(xy[:, 0], xy[:, 1]))) for g in geoms]
    if not gs:
        return np.zeros(forma, np.float32)
    fino = rasterize(gs, (forma[0] * k, forma[1] * k), transform=T * Affine.scale(1 / k), dtype="uint8")
    return fino.reshape(forma[0], k, forma[1], k).mean(axis=(1, 3)).astype(np.float32)


def ems_capa(activacion, producto, capa):
    base = EMS_ACTIVACIONES[activacion] / producto
    f = next(base.glob(f"*_{capa}_v1.json"), None)
    return [shape(x["geometry"]) for x in json.loads(f.read_text())["features"] if x.get("geometry")] if f else []
