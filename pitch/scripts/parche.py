# /// script
# requires-python = ">=3.11"
# dependencies = ["pystac-client>=0.8", "odc-stac>=0.3.10", "rasterio>=1.4", "pillow>=10", "numpy"]
# ///
"""Un trozo de suelo sin humo a 20 m para la presentación, fuera de la escena: Sentinel-2 de la misma
pasada que la escena (26 jul, S2A, la del par oficial), en su misma cuadrícula UTM 30N, con el humo quitado
como en sin_humo.py.

    uv run pitch/scripts/parche.py <oeste> <sur> <este> <norte> <salida.jpg>

    uv run pitch/scripts/parche.py 315900 4444920 337100 4496200 pitch/public/textures/oeste-sin-humo.jpg

Los límites van en metros UTM 30N y en múltiplos de 20, como los de la escena. Sus coordenadas en la
escena van en WEST_PATCH de pitch/src/scene/coords.ts.
"""
import sys

import numpy as np
from odc.stac import load
from PIL import Image
from pystac_client import Client
from rasterio.warp import transform_bounds
from sin_humo import quitar_humo

STAC = "https://earth-search.aws.element84.com/v1"
COLECCION = "sentinel-2-c1-l2a"
FECHA, SATELITE = "2026-07-26", "sentinel-2a"
CRS = "EPSG:32630"
GANANCIA = 2.5  # el render de la app
BANDAS = ("red", "green", "blue", "nir08", "swir22")  # B04 B03 B02 B8A B12


def main():
    oeste, sur, este, norte = (float(v) for v in sys.argv[1:5])
    salida = sys.argv[5]
    bbox = transform_bounds(CRS, "EPSG:4326", oeste, sur, este, norte)
    items = [it for it in Client.open(STAC).search(collections=[COLECCION], bbox=bbox, datetime=FECHA).item_collection()
             if it.properties.get("platform") == SATELITE]
    print(f"{len(items)} teselas de {SATELITE} el {FECHA}")
    ds = load(items, bands=list(BANDAS), x=(oeste, este), y=(sur, norte), crs=CRS, resolution=20,
              groupby="solar_day").isel(time=0)
    banda = items[0].assets["red"].extra_fields.get("raster:bands", [{}])[0]
    escala, offset = banda.get("scale", 1e-4), banda.get("offset", -0.1)
    dn = np.stack([ds[b].values for b in BANDAS], axis=-1)
    refl = np.clip((dn.astype("float32") * escala + offset) * GANANCIA, 0, 1)
    tc, sw = refl[..., [0, 1, 2]], refl[..., [4, 3, 0]]
    suelo = quitar_humo(tc, sw)
    Image.fromarray((suelo * 255).round().astype("uint8")).save(salida, quality=90)
    izq, abajo, der, arriba = ds.odc.geobox.extent.boundingbox
    print(f"{salida}: {suelo.shape[1]} x {suelo.shape[0]} px; UTM 30N {izq:.0f} {abajo:.0f} {der:.0f} {arriba:.0f}")


if __name__ == "__main__":
    main()
