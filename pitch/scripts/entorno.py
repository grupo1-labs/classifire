# /// script
# requires-python = ">=3.11"
# dependencies = ["pystac-client>=0.8", "odc-stac>=0.3.10", "rasterio>=1.4", "pillow>=10", "numpy"]
# ///
"""El entorno de la escena para la presentación: Sentinel-2 de la misma pasada que la escena (y que el
par oficial de Ávila-Madrid: 26 jul, S2A; fuera de su franja, de S2B del mismo día), más grande y a menos resolución, con el mismo render (lineal ×2,5). Así, alrededor de la
escena de 20 m/px no se salta directamente a la textura de la NASA (1,85 km/px).

    uv run pitch/scripts/entorno.py pitch/public/textures

Escribe en esa carpeta (la presentación las usa):
    entorno-26jul.jpg          el True Color a 80 m/px (R=B04 G=B03 B=B02, ganancia 2,5)
    entorno-26jul-swir.jpg     el SWIR (R=B12 G=B8A B=B04, ganancia 2,5): lo que ya ha visto la línea de
                               barrido, y de él quitan el humo sin_humo.py y humo.py
    entorno-26jul-datos.png    dónde hay dato (blanco) y dónde no (negro), a 1/4 de resolución
    entorno-26jul-pasada.png   qué es de la pasada de la escena (blanco), a 1/4: el humo solo se toma de ahí

e imprime los límites UTM 30N, que van en SURROUNDINGS de pitch/src/scene/coords.ts.
"""

import sys
from pathlib import Path

import numpy as np
from odc.stac import load
from PIL import Image
from pystac_client import Client

STAC = "https://earth-search.aws.element84.com/v1"
COLECCION = "sentinel-2-c1-l2a"
# Primero la pasada de la escena (26 jul, S2A, 11:20 UTC, la del par oficial); lo que queda fuera de su
# franja se rellena con la de S2B del mismo día (el 16 oct, el 18,5 %: con las dos, el 100 %).
PASADAS = [("2026-07-26", "sentinel-2a"), ("2026-07-26", "sentinel-2b")]
DIA = "26jul"  # en los nombres de lo que escribe
BBOX = (-6.3, 39.3, -2.7, 41.5)  # unos 300 x 245 km alrededor de la escena
CRS = "EPSG:32630"  # el de la escena
RESOLUCION = 80
GANANCIA = 2.5  # el render de scripts/descargar_escenas.py y de la app
BANDAS = ("red", "green", "blue", "nir08", "swir22")  # B04 B03 B02 B8A B12


def main():
    salida = Path(sys.argv[1])
    salida.mkdir(parents=True, exist_ok=True)
    catalogo = Client.open(STAC)
    tc, swir, datos, primera, geobox = None, None, None, None, None
    for fecha, satelite in PASADAS:
        items = [it for it in catalogo.search(collections=[COLECCION], bbox=BBOX, datetime=fecha).item_collection()
                 if it.properties.get("platform") == satelite]
        if not items:
            continue
        ds = load(items, bands=list(BANDAS), bbox=BBOX, crs=CRS, resolution=RESOLUCION,
                  groupby="solar_day", resampling="average").isel(time=0)
        banda = items[0].assets["red"].extra_fields.get("raster:bands", [{}])[0]
        escala, offset = banda.get("scale", 1e-4), banda.get("offset", -0.1)
        dn = np.stack([ds[b].values for b in BANDAS], axis=-1)
        validos = (dn > 0).all(-1)
        refl = np.clip((dn.astype("float32") * escala + offset) * GANANCIA, 0, 1)
        if tc is None:
            tc = np.zeros(refl.shape[:2] + (3,), "float32")
            swir = np.zeros_like(tc)
            datos, primera, geobox = np.zeros(validos.shape, bool), validos.copy(), ds.odc.geobox
        nuevos = validos & ~datos
        tc[nuevos] = refl[nuevos][:, [0, 1, 2]]   # B04 B03 B02
        swir[nuevos] = refl[nuevos][:, [4, 3, 0]]  # B12 B8A B04
        datos |= validos
        print(f"{fecha} {satelite}: {len(items)} teselas, rellenan el {100 * nuevos.mean():.1f} %")
    Image.fromarray((tc * 255).round().astype("uint8")).save(salida / f"entorno-{DIA}.jpg", quality=88)
    Image.fromarray((swir * 255).round().astype("uint8")).save(salida / f"entorno-{DIA}-swir.jpg", quality=88)
    for nombre, mascara in (("datos", datos), ("pasada", primera)):
        img = Image.fromarray((mascara * 255).astype("uint8"))
        img.resize((img.width // 4, img.height // 4), Image.BILINEAR).save(salida / f"entorno-{DIA}-{nombre}.png")

    izq, abajo, der, arriba = geobox.extent.boundingbox
    print(f"tamaño {tc.shape[1]} x {tc.shape[0]} px; con dato {100 * datos.mean():.1f} %, de la pasada {100 * primera.mean():.1f} %")
    print(f"límites UTM 30N: izquierda {izq:.0f}, abajo {abajo:.0f}, derecha {der:.0f}, arriba {arriba:.0f}")


if __name__ == "__main__":
    main()
