# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4", "pystac-client>=0.8"]
# ///
"""R08: bandas nativas de la pasada del 24 jul (S2C, tesela 30TUK) en la ventana del fuego, sin remuestrear:
B02, B03, B04 y B08 a 10 m; B8A, B11, B12 y SCL a 20 m. Nuestras bandas.tif están todas a 20 m (las de 10 m,
con medias de 2×2 del COG), así que no sirven para medir el pansharpening.

Uso (desde la raíz del repo):
    uv run research/prototipos/r8-superresolucion/descargar_10m.py   # ~1–2 min, lecturas parciales de los COG

Crea data/external/sentinel2-10m/sierra-oeste-2026/2026-07-24_S2C/ con b10m.tif y b20m.tif (reflectancia BOA
×10000, uint16, 0 = sin dato, como bandas.tif) y metadatos.json. Las dos mallas están alineadas: el píxel
(i, j) de 20 m cubre los (2i..2i+1, 2j..2j+1) de 10 m. Al final comprueba que las bandas de 20 m coinciden
con bandas.tif y que sus bandas de 10 m agregadas coinciden con las medias de 2×2.
"""

import json
from pathlib import Path

import numpy as np
import rasterio
from pystac_client import Client
from rasterio.transform import from_origin
from rasterio.windows import from_bounds

STAC = "https://earth-search.aws.element84.com/v1"
COLECCION = "sentinel-2-c1-l2a"
ITEM = "S2C_T30TUK_20260724T111043_L2A"
# bbox del fuego del 24 jul (regla de R01 a 20 m, 21.027 px) + 1 km, sobre la malla de 20 m (UTM 30N)
OESTE, SUR, ESTE, NORTE = 342380, 4454040, 394240, 4495920
A10 = {"blue": "B02", "green": "B03", "red": "B04", "nir": "B08"}
A20 = {"nir08": "B8A", "swir16": "B11", "swir22": "B12", "scl": "SCL"}
L2A = Path("data/external/sentinel2/sierra-oeste-2026/2026-07-24_S2C/bandas.tif")
SALIDA = Path("data/external/sentinel2-10m/sierra-oeste-2026/2026-07-24_S2C")
ENV = dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif", GDAL_HTTP_MAX_RETRY=4)


def leer(item, asset):
    with rasterio.open(item.assets[asset].href) as src:
        v = from_bounds(OESTE, SUR, ESTE, NORTE, transform=src.transform)
        assert abs(v.col_off - round(v.col_off)) < 1e-6 and abs(v.row_off - round(v.row_off)) < 1e-6, v
        return src.read(1, window=v.round_offsets().round_lengths()), src.crs


def a_reflectancia_x10000(item, asset, dn):
    """Como scripts/descargar_escenas.py: ρ = DN·escala + offset, ×10000, recortada a 1..65535; 0 = sin dato."""
    banda = item.assets[asset].extra_fields.get("raster:bands", [{}])[0]
    refl = dn.astype(np.float32) * banda.get("scale", 1e-4) + banda.get("offset", -0.1)
    return np.where(dn == 0, 0, np.clip(np.round(refl * 10000), 1, 65535)).astype(np.uint16)


def guardar(ruta, capas, res, crs):
    alto, ancho = next(iter(capas.values())).shape
    perfil = dict(driver="GTiff", width=ancho, height=alto, count=len(capas), dtype="uint16", nodata=0, crs=crs,
                  transform=from_origin(OESTE, NORTE, res, res), compress="deflate", tiled=True, predictor=2)
    with rasterio.open(ruta, "w", **perfil) as dst:
        for i, (nombre, capa) in enumerate(capas.items(), start=1):
            dst.write(capa, i)
            dst.set_band_description(i, nombre)


def comprobar():
    """Contra bandas.tif, al sur del solape con la tesela 30TUL (allí el mosaico puede tomar la otra tesela):
    las de 20 m son las mismas salvo ±1 (descargar_escenas.py trunca y aquí se redondea) y las de 10 m de
    bandas.tif son la media de 2×2 (la vista general del COG), no el vecino más próximo."""
    with rasterio.open(L2A) as s:
        v = from_bounds(OESTE, SUR, ESTE, NORTE, transform=s.transform).round_offsets().round_lengths()
        ref = {n: s.read(i, window=v).astype(np.int32) for i, n in enumerate(s.descriptions, 1)}
    with rasterio.open(SALIDA / "b20m.tif") as s:
        b20 = {n: s.read(i).astype(np.int32) for i, n in enumerate(s.descriptions, 1)}
    with rasterio.open(SALIDA / "b10m.tif") as s:
        b10 = {n: s.read(i).astype(np.float64) for i, n in enumerate(s.descriptions, 1)}
    sur = slice((NORTE - SOLAPE_30TUL) // 20 + 1, None)
    iguales = {n: float(np.mean(np.abs(b20[n] - ref[n])[sur] <= 1)) for n in ("B8A", "B11", "B12", "SCL")}
    media2x2 = {}
    for n, x in b10.items():
        m = x.reshape(x.shape[0] // 2, 2, x.shape[1] // 2, 2).mean(axis=(1, 3))
        media2x2[n] = float(np.percentile(np.abs(m - ref[n])[sur], 99))
    print("±1 frente a bandas.tif:", iguales, "· P99 de |media 2×2 − bandas.tif| (DN):", media2x2)
    assert min(iguales.values()) > 0.999, iguales
    assert max(media2x2.values()) <= 1.5, media2x2
    return iguales, media2x2


SOLAPE_30TUL = 4490220  # borde sur de la tesela 30TUL (UTM N)


def main():
    item = Client.open(STAC).search(collections=[COLECCION], ids=[ITEM]).item_collection()[0]
    SALIDA.mkdir(parents=True, exist_ok=True)
    with rasterio.Env(**ENV):
        for res, assets, archivo in ((10, A10, "b10m.tif"), (20, A20, "b20m.tif")):
            if (SALIDA / archivo).exists():
                continue
            capas = {}
            for asset, nombre in assets.items():
                dn, crs = leer(item, asset)
                capas[nombre] = dn.astype(np.uint16) if nombre == "SCL" else a_reflectancia_x10000(item, asset, dn)
                print(nombre, capas[nombre].shape, flush=True)
            guardar(SALIDA / archivo, capas, res, crs)
    iguales, media2x2 = comprobar()
    md = {"item": ITEM, "coleccion": COLECCION, "stac": STAC, "crs": "EPSG:32630", "bbox_utm": [OESTE, SUR, ESTE, NORTE],
          "hora_utc": item.datetime.isoformat(), "fraccion_a_1_de_bandas_tif": iguales,
          "p99_media2x2_menos_bandas_tif_dn": media2x2}
    (SALIDA / "metadatos.json").write_text(json.dumps(md, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
