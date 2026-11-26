# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4"]
# ///
"""Datos públicos para R05 en la malla de cada zona: MDT (Copernicus GLO-30), usos del suelo
(ESA WorldCover 2021) y posición del sol de cada escena (STAC de Earth Search). Solo sirven en
los escenarios 2 y 4, o para etiquetar el catálogo de falsos positivos.

Uso (desde la raíz del repo; ~1 min, lee solo los bloques necesarios de los COG remotos):
    uv run research/prototipos/r5-falsos-positivos/auxiliares.py
Escribe data/external/auxiliares/<zona>/mdt.tif, worldcover.tif y sol.json.
"""

import json
import math
import urllib.request
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_bounds

S2 = Path("data/external/sentinel2")
AUX = Path("data/external/auxiliares")
MDT = ("https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM/"
       "Copernicus_DSM_COG_10_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM.tif")
WORLDCOVER = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_{ns}{lat:02d}{ew}{lon:03d}_Map.tif"
STAC = "https://earth-search.aws.element84.com/v1/collections/sentinel-2-c1-l2a/items/{}"
# Clases de WorldCover v200
CLASES = {10: "arbolado", 20: "matorral", 30: "pastizal", 40: "cultivo", 50: "urbano", 60: "suelo_desnudo",
          70: "nieve", 80: "agua", 90: "humedal", 95: "manglar", 100: "musgo"}


def teselas(plantilla, oeste, sur, este, norte, paso):
    """URL de las teselas de `paso` grados (nombradas por su esquina suroeste) que cubren el rectángulo."""
    return [plantilla.format(ns="N" if la >= 0 else "S", lat=abs(la), ew="E" if lo >= 0 else "W", lon=abs(lo))
            for la in range(math.floor(sur / paso) * paso, math.ceil(norte / paso) * paso, paso)
            for lo in range(math.floor(oeste / paso) * paso, math.ceil(este / paso) * paso, paso)]


def a_malla(urls, perfil, resampling, nodata):
    """Mosaico de COG remotos llevado a la malla de una escena."""
    out = np.full((perfil["height"], perfil["width"]), nodata, np.float32)
    for u in urls:
        with rasterio.open("/vsicurl/" + u) as src, WarpedVRT(
                src, crs=perfil["crs"], transform=perfil["transform"], width=perfil["width"],
                height=perfil["height"], resampling=resampling, nodata=nodata) as vrt:
            a = vrt.read(1).astype(np.float32)
        out = np.where(a != nodata, a, out)
    return out


def sol(escena):
    """Azimut y elevación del sol de una escena: media de los de sus productos en el STAC."""
    ids = [p["id"] for p in json.loads((escena / "metadatos.json").read_text())["productos"]]
    props = [json.load(urllib.request.urlopen(STAC.format(i), timeout=60))["properties"] for i in ids]
    return {"azimut": float(np.mean([p["view:sun_azimuth"] for p in props])),
            "elevacion": float(np.mean([p["view:sun_elevation"] for p in props])), "productos": ids}


def main():
    for zona in sorted(p for p in S2.iterdir() if p.is_dir()):
        escenas = sorted(p for p in zona.iterdir() if (p / "bandas.tif").exists())
        with rasterio.open(escenas[0] / "bandas.tif") as s:  # las escenas de una zona comparten malla (R07)
            perfil = dict(driver="GTiff", crs=s.crs, transform=s.transform, width=s.width, height=s.height,
                          count=1, compress="deflate")
            caja = transform_bounds(s.crs, "EPSG:4326", *s.bounds)
        salida = AUX / zona.name
        salida.mkdir(parents=True, exist_ok=True)
        mdt = a_malla(teselas(MDT, *caja, 1), perfil, Resampling.bilinear, -9999)
        with rasterio.open(salida / "mdt.tif", "w", **perfil, dtype="float32", nodata=-9999) as d:
            d.write(mdt, 1)
        wc = a_malla(teselas(WORLDCOVER, *caja, 3), perfil, Resampling.mode, 0)
        with rasterio.open(salida / "worldcover.tif", "w", **perfil, dtype="uint8", nodata=0) as d:
            d.write(wc.astype(np.uint8), 1)
        soles = {e.name: sol(e) for e in escenas}
        (salida / "sol.json").write_text(json.dumps(soles, indent=1))
        clases, n = np.unique(wc, return_counts=True)
        print(f"{zona.name}: MDT {np.nanmin(np.where(mdt > -9999, mdt, np.nan)):.0f}–{mdt.max():.0f} m; WorldCover "
              + ", ".join(f"{CLASES.get(int(c), int(c))} {v / wc.size:.1%}" for c, v in zip(clases, n))
              + "; sol " + ", ".join(f"{k[:10]} {v['elevacion']:.1f}°/{v['azimut']:.1f}°" for k, v in soles.items()))
        assert (mdt > -9999).all() and (wc > 0).mean() > 0.99, "faltan datos del MDT o de WorldCover"


if __name__ == "__main__":
    main()
