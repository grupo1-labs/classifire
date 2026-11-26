# /// script
# requires-python = ">=3.11"
# dependencies = ["pystac-client>=0.8", "odc-stac>=0.3.10", "rasterio>=1.4", "pillow>=10"]
# ///
"""Descarga escenas Sentinel-2 L2A de Earth Search (AWS, sin cuenta) recortadas a
una zona, y genera las composiciones True Color y SWIR con un render lineal ×2,5.
No es el render por defecto de Copernicus Browser: ver
research/teledeteccion/render-a-reflectancia.md.

Uso (desde la raíz del repo):
    uv run scripts/descargar_escenas.py data/external/sentinel2/sierra-oeste-2026 2026-07-24 2026-07-26
    uv run scripts/descargar_escenas.py data/external/sentinel2/tres-cantos-2025 2025-08-13 --zona tres-cantos
    uv run scripts/descargar_escenas.py data/external/sentinel2/niebla-2026 2026-08-05 --zona niebla --resolucion 60

Por cada fecha y satélite crea <salida>/<fecha>_<satélite>/ con:
    bandas.tif              reflectancia BOA x10000 (uint16, 0 = sin dato) de
                            B02 B03 B04 B08 B8A B11 B12, más SCL (clasificación),
                            y en sus metadatos la hora de adquisición en UTC
                            (ACQUISITION_DATETIME: la media de sus teselas)
    true_color.png / .tif   R=B04 G=B03 B=B02, ganancia 2,5
    swir.png / .tif         R=B12 G=B8A B=B04, ganancia 2,5
    metadatos.json          productos de origen, hora, nubosidad, CRS, resolución
"""

import argparse
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import rasterio
from odc.stac import load
from PIL import Image
from pystac_client import Client

STAC = "https://earth-search.aws.element84.com/v1"
COLECCION = "sentinel-2-c1-l2a"
# Zonas predefinidas (oeste, sur, este, norte en grados WGS84)
ZONAS = {
    # Incendio de julio de 2026: de Burgohondo (Ávila) a Villa del Prado y Navas
    # del Rey (Madrid), con margen para que el área quemada no toque los bordes
    "sierra-oeste": (-4.95, 40.15, -4.05, 40.60),
    # Incendio de agosto de 2025: Tres Cantos y Monte de Viñuelas
    "tres-cantos": (-3.82, 40.54, -3.52, 40.72),
    # Los pares oficiales de La Mierla (21 jul) y Niebla (8 ago), con margen: sus escenas de referencia, a 60 m
    "la-mierla": (-3.75, 40.70, -2.40, 41.50),
    "niebla": (-7.15, 37.20, -6.15, 37.80),
}
# UTM 30N, el nativo de las teselas Sentinel-2 de la Sierra Oeste. Niebla está en el huso 29 y se baja también
# en este: el registro la sitúa igual
CRS = "EPSG:32630"
# Clave del asset en Earth Search -> nombre de banda Sentinel-2
ASSETS = {
    "blue": "B02", "green": "B03", "red": "B04", "nir": "B08",
    "nir08": "B8A", "swir16": "B11", "swir22": "B12", "scl": "SCL",
}
COMPOSICIONES = {"true_color": ("B04", "B03", "B02"), "swir": ("B12", "B8A", "B04")}
GANANCIA = 2.5  # pendiente de HighlightCompressVisualizer(0, 0.4), sin su compresión de luces: no es el render por defecto


def escala_offset(item, asset):
    """Escala y offset para pasar de DN a reflectancia (offset -0,1 desde la baseline 04.00)."""
    bandas = item.assets[asset].extra_fields.get("raster:bands", [{}])
    return bandas[0].get("scale", 1e-4), bandas[0].get("offset", -0.1)


def a_reflectancia(dn, escala, offset):
    """DN -> reflectancia float32, con NaN donde no hay dato (DN = 0)."""
    refl = dn.astype("float32") * escala + offset
    refl[dn == 0] = np.nan
    return refl


def renderizar(refl, canales):
    """Composición RGB de 8 bits como Copernicus Browser: ganancia y recorte a [0, 1]."""
    rgb = np.stack([refl[b] for b in canales], axis=-1) * GANANCIA
    return (np.nan_to_num(np.clip(rgb, 0, 1)) * 255).round().astype("uint8")


def hora_de_adquisicion(items):
    """La hora de la escena en UTC, al segundo: la media de las de sus teselas (en la Sierra Oeste, de
    11:19:50 a 11:20:08 el 24 jul). La lee la aplicación (wildfire.inputs.acquisition)."""
    media = sum(it.datetime.timestamp() for it in items) / len(items)
    return datetime.fromtimestamp(round(media), timezone.utc).isoformat().replace("+00:00", "Z")


def guardar_tif(ruta, capas, perfil, descripciones, etiquetas=None):
    with rasterio.open(ruta, "w", **perfil, count=len(capas), dtype=capas[0].dtype) as dst:
        for i, (capa, desc) in enumerate(zip(capas, descripciones), start=1):
            dst.write(capa, i)
            dst.set_band_description(i, desc)
        if etiquetas:
            dst.update_tags(**etiquetas)


def procesar(items, carpeta, bbox, resolucion):
    ds = load(items, bands=list(ASSETS), bbox=bbox, crs=CRS, resolution=resolucion,
              groupby="solar_day").isel(time=0)
    escalas = {a: escala_offset(items[0], a) for a in ASSETS if a != "scl"}
    refl = {ASSETS[a]: a_reflectancia(ds[a].values, *escalas[a]) for a in escalas}

    carpeta.mkdir(parents=True, exist_ok=True)
    perfil = dict(driver="GTiff", width=ds.sizes["x"], height=ds.sizes["y"],
                  crs=CRS, transform=ds.odc.geobox.affine, compress="deflate", tiled=True)

    nombres = list(refl)
    capas = [np.nan_to_num(np.clip(refl[b] * 10000, 1, 65535)).astype("uint16") for b in nombres]
    guardar_tif(carpeta / "bandas.tif", capas + [ds["scl"].values.astype("uint16")],
                {**perfil, "nodata": 0}, nombres + ["SCL"],
                {"ACQUISITION_DATETIME": hora_de_adquisicion(items)})

    for nombre, canales in COMPOSICIONES.items():
        rgb = renderizar(refl, canales)
        Image.fromarray(rgb).save(carpeta / f"{nombre}.png")
        guardar_tif(carpeta / f"{nombre}.tif", list(rgb.transpose(2, 0, 1)), perfil, list(canales))

    metadatos = {
        "coleccion": COLECCION, "stac": STAC, "bbox_wgs84": bbox, "crs": CRS,
        "resolucion_m": resolucion, "tamano_px": [ds.sizes["x"], ds.sizes["y"]],
        "ganancia_render": GANANCIA,
        "productos": [{"id": it.id, "hora_utc": it.datetime.isoformat(),
                       "plataforma": it.properties.get("platform"),
                       "tesela": it.properties.get("grid:code"),
                       "nubes_pct": it.properties.get("eo:cloud_cover")} for it in items],
    }
    (carpeta / "metadatos.json").write_text(json.dumps(metadatos, indent=2, ensure_ascii=False))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("salida", type=Path, help="carpeta de salida (p. ej. data/external/sentinel2/sierra-oeste-2026)")
    p.add_argument("fechas", nargs="+", help="fechas AAAA-MM-DD")
    p.add_argument("--zona", choices=ZONAS, default="sierra-oeste", help="zona predefinida")
    p.add_argument("--bbox", type=float, nargs=4, metavar=("OESTE", "SUR", "ESTE", "NORTE"),
                   help="bbox en grados WGS84; tiene prioridad sobre --zona")
    p.add_argument("--resolucion", type=int, default=20, help="metros por píxel (10, 20 o 60)")
    args = p.parse_args()
    bbox = tuple(args.bbox) if args.bbox else ZONAS[args.zona]

    catalogo = Client.open(STAC)
    for fecha in args.fechas:
        items = catalogo.search(collections=[COLECCION], bbox=bbox, datetime=fecha).item_collection()
        # Algunos días pasan dos satélites por órbitas contiguas: una escena por satélite
        por_satelite = defaultdict(list)
        for it in items:
            por_satelite[it.properties["platform"]].append(it)
        if not por_satelite:
            print(f"{fecha}: sin escenas")
        for satelite, grupo in sorted(por_satelite.items()):
            carpeta = args.salida / f"{fecha}_{satelite.replace('sentinel-', 'S').upper()}"
            print(f"{fecha} {satelite}: {len(grupo)} teselas -> {carpeta}")
            procesar(grupo, carpeta, bbox, args.resolucion)


if __name__ == "__main__":
    main()
