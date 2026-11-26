"""La verdad de referencia de R22, en la malla de cada caso.

- Sierra Oeste: el quemado de EMSR900 de cualquier producto y fecha (`ems_cualquiera`, como `comun.quemado_ems`
  de R05) y la zona lejos de él (`lejos_de_ems`, >100 m de quemado o zona no analizada, `comun.fuera_de_ems`).
- Tres Cantos 2025 y los sitios trampa: los polígonos de EFFIS (`effis_en_malla`), que se bajan con effis.py
  (los de Tres Cantos, con `effis_tres_cantos`).
"""
import json
import pickle
import sys
from functools import cache
from pathlib import Path

import numpy as np
import rasterio
import shapely
from pyproj import Transformer
from rasterio.features import rasterize
from rasterio.warp import Resampling, reproject
from scipy import ndimage as ndi
from shapely.geometry import Polygon, shape

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[2]
sys.path.insert(0, str(REPO / "backend"))
from tests.acceptance import r09_ref  # noqa: E402
from tests.acceptance.cases import EMS, EMSR900  # noqa: E402

CASOS = REPO / "data/external/casos"
CASOS_SO = REPO / "data/external/r22-trampas/casos-so"
# En muestra (16, 24 y 26 jul: se ajustaron con ellas los umbrales de R05) y fuera de muestra.
SIERRA = {
    "16jul": CASOS / "sierra-oeste-2026-07-16",
    "24jul": CASOS / "sierra-oeste-2026-07-24",
    "26jul": CASOS / "sierra-oeste-2026-07-26",
    "29jul": CASOS_SO / "sierra-oeste-2026_2026-07-29_S2B",
    "2ago": CASOS_SO / "sierra-oeste-2026_2026-08-02_S2A",
    "8ago": CASOS_SO / "sierra-oeste-2026_2026-08-08_S2B",
}
EN_MUESTRA = ("16jul", "24jul", "26jul")
NOMBRE_SO = {"16jul": "sierra-oeste-2026_2026-07-16_S2A", "24jul": "sierra-oeste-2026_2026-07-24_S2C",
             "26jul": "sierra-oeste-2026_2026-07-26_S2A"}
TRES_CANTOS = {"tc13ago": CASOS_SO / "tres-cantos-2025_2025-08-13_S2B", "tc15ago": CASOS_SO / "tres-cantos-2025_2025-08-15_S2C"}
TC_BBOX = (-3.82, 40.54, -3.52, 40.72)


def _raster(geoms_lonlat, T, crs, shape_, all_touched):
    to = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
    g = [shapely.transform(x, lambda xy: np.column_stack(to.transform(xy[:, 0], xy[:, 1]))) for x in geoms_lonlat]
    if not g:
        return np.zeros(shape_, bool)
    return rasterize(g, shape_, transform=T, all_touched=all_touched, dtype="uint8").astype(bool)


@cache
def _capa_ems(capa):
    """Los polígonos de una capa de EMSR900, de todos los productos y fechas, con caché en WKB (los JSON pesan 1,6 GB)."""
    cache_wkb = REPO / f"data/external/r22-trampas/ems-{capa}.pkl"
    if cache_wkb.exists():
        return tuple(shapely.from_wkb(pickle.loads(cache_wkb.read_bytes())))
    g = [shape(f["geometry"]) for prod in EMSR900 for p in sorted((EMS / prod).glob(f"*_{capa}_v1.json"))
         for f in json.loads(p.read_text(encoding="utf-8"))["features"] if f.get("geometry")]
    cache_wkb.write_bytes(pickle.dumps(shapely.to_wkb(g)))
    return tuple(g)


def _ems(capas):
    return tuple(g for capa in capas for g in _capa_ems(capa))


NATIVA = REPO / "data/external/sentinel2/sierra-oeste-2026/2026-07-24_S2C/bandas.tif"  # la malla de todas las fechas


@cache
def _nativa(capas, all_touched):
    """La unión de las capas de EMSR900 en la malla nativa de 20 m de Sierra Oeste, con caché en .npy."""
    ruta = REPO / f"data/external/r22-trampas/ems-{'-'.join(capas)}-{int(all_touched)}.npy"
    if ruta.exists():
        return np.load(ruta)
    with rasterio.open(NATIVA) as s:
        T, crs, shp = s.transform, s.crs, (s.height, s.width)
    m = _raster(_ems(capas), T, crs, shp, all_touched)
    np.save(ruta, m)
    return m


def _a_caso(m, caso, minimo=0.5):
    """Una máscara de la malla nativa en la malla del caso: la fracción de cada píxel del caso, ≥ `minimo`."""
    with rasterio.open(NATIVA) as s:
        T0, crs0 = s.transform, s.crs
    T, crs, shp = r09_ref.case_grid(caso)
    out = np.zeros(shp, np.float32)
    reproject(m.astype(np.float32), out, src_transform=T0, src_crs=crs0, dst_transform=T, dst_crs=crs,
              resampling=Resampling.average if abs(T.a) > abs(T0.a) else Resampling.nearest)
    return out >= minimo


def ems_cualquiera(caso):
    return _a_caso(_nativa(("observedEventA",), False), caso)


def lejos_de_ems(caso, margen_m=100):
    e = _nativa(("observedEventA", "notAnalysedA"), True)
    lejos = ndi.distance_transform_edt(~e, sampling=20.0) > margen_m
    return _a_caso(lejos, caso, minimo=0.999)


def _effis_polys(lista):
    return [Polygon(a) for i in lista for a in i["anillos"] if len(a) >= 4]


def effis_en_malla(sitio, T, crs, shp, desde="2024-01-01", hasta="9999"):
    """Las cicatrices de EFFIS del sitio con fecha en [desde, hasta)."""
    datos = json.loads((REPO / "data/external/r22-trampas/effis.json").read_text())
    lista = [i for i in datos.get(sitio, []) if desde <= i["fecha"] < hasta]
    return _raster(_effis_polys(lista), T, crs, shp, all_touched=False)


def effis_tres_cantos():
    """Los incendios de EFFIS en el recuadro de Tres Cantos, con caché en data/external/r22-trampas/effis.json."""
    ruta = REPO / "data/external/r22-trampas/effis.json"
    datos = json.loads(ruta.read_text())
    if "tres-cantos" not in datos:
        import effis
        datos["tres-cantos"] = effis.incendios(TC_BBOX)
        ruta.write_text(json.dumps(datos))
    return datos["tres-cantos"]


def effis_tc(caso):
    """El incendio de Tres Cantos (EFFIS, 12 ago 2025, 2.037 ha, y el de Colmenar del mismo día) en la malla."""
    T, crs, shp = r09_ref.case_grid(caso)
    lista = [i for i in effis_tres_cantos() if i["fecha"] == "2025-08-12"]
    return _raster(_effis_polys(lista), T, crs, shp, all_touched=False)


def lejos_de_effis_tc(caso, margen_m=100):
    T, crs, shp = r09_ref.case_grid(caso)
    e = _raster(_effis_polys(effis_tres_cantos()), T, crs, shp, all_touched=True)
    return ndi.distance_transform_edt(~e, sampling=(abs(T.e), abs(T.a))) > margen_m
