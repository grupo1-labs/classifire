# /// script
# requires-python = ">=3.11"
# dependencies = ["rasterio>=1.4", "numpy"]
# ///
"""El relieve de la escena para la presentación: el Copernicus DEM GLO-30 (ESA, gratuito; en AWS sin
cuenta) en la misma cuadrícula UTM 30N que el entorno Sentinel-2 (pitch/scripts/entorno.py), a 200 m.

    uv run pitch/scripts/relieve.py pitch/public/textures/relieve.bin

Las teselas son COG de 1° x 1° a 30 m: se leen solo sus vistas reducidas, por rangos HTTP, sin
descargarlas enteras. Escribe la altura en metros sobre el nivel del mar, uint16 little-endian, fila a
fila desde el norte, e imprime el tamaño, que va en RELIEF de pitch/src/scene/coords.ts.

Atribución: © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under
COPERNICUS by the European Union and ESA; all rights reserved.
"""
import math
import sys

import numpy as np
import rasterio
from rasterio.merge import merge
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject

URL = "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_{t}_DEM/Copernicus_DSM_COG_10_{t}_DEM.tif"
# Los límites del entorno (UTM 30N), los de SURROUNDINGS en coords.ts
IZQ, ABAJO, DER, ARRIBA = 215_360, 4_350_080, 525_920, 4_599_600
RESOLUCION = 200
OESTE, SUR, ESTE, NORTE = -6.5, 39.1, -2.5, 41.7  # con margen alrededor del entorno


def tesela(lat, lon):
    return f"{'N' if lat >= 0 else 'S'}{abs(lat):02d}_00_{'E' if lon >= 0 else 'W'}{abs(lon):03d}_00"


def main():
    destino = sys.argv[1]
    urls = [URL.format(t=tesela(lat, lon))
            for lat in range(math.floor(SUR), math.ceil(NORTE))
            for lon in range(math.floor(OESTE), math.ceil(ESTE))]
    print(f"{len(urls)} teselas del Copernicus DEM")
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif"):
        fuentes = [rasterio.open(u) for u in urls]
        # a unos 180 m: GDAL lee las vistas reducidas de los COG
        mosaico, transformada = merge(fuentes, bounds=(OESTE, SUR, ESTE, NORTE), res=(1 / 600, 1 / 600),
                                      resampling=Resampling.average)
        crs = fuentes[0].crs
    ancho, alto = round((DER - IZQ) / RESOLUCION), round((ARRIBA - ABAJO) / RESOLUCION)
    alturas = np.zeros((alto, ancho), dtype="float32")
    reproject(mosaico[0].astype("float32"), alturas, src_transform=transformada, src_crs=crs,
              dst_transform=from_origin(IZQ, ARRIBA, RESOLUCION, RESOLUCION), dst_crs="EPSG:32630",
              resampling=Resampling.bilinear)
    np.clip(alturas, 0, 65535).round().astype("<u2").tofile(destino)
    print(f"tamaño {ancho} x {alto} px a {RESOLUCION} m; alturas de {alturas.min():.0f} a {alturas.max():.0f} m")


if __name__ == "__main__":
    main()
