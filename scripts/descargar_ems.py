# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Descarga y descomprime todos los productos de una activación de Copernicus EMS
Rapid Mapping (delineaciones, grading, primeras estimaciones) usando su API pública.

Uso (desde la raíz del repo):
    uv run scripts/descargar_ems.py EMSR900 data/external/ems-emsr900

Crea <salida>/activacion.json con los metadatos y una carpeta por producto,
AOI<nn>_<tipo>_M<monitorización>/, con shapefile, GeoJSON, GPKG y mapas en PDF.
"""

import argparse
import io
import json
import urllib.request
import zipfile
from pathlib import Path

API = "https://rapidmapping.emergency.copernicus.eu/backend/dashboard-api/public-activations/?code={}"
CABECERAS = {"User-Agent": "Mozilla/5.0"}


def descargar(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=CABECERAS), timeout=600) as r:
        return r.read()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("codigo", help="código de la activación, p. ej. EMSR900")
    p.add_argument("salida", type=Path, help="carpeta de salida")
    args = p.parse_args()

    args.salida.mkdir(parents=True, exist_ok=True)
    activacion = json.loads(descargar(API.format(args.codigo)))["results"][0]
    (args.salida / "activacion.json").write_text(json.dumps(activacion, indent=2, ensure_ascii=False))

    for aoi in activacion["aois"]:
        for prod in aoi["products"]:
            nombre = f"AOI{aoi['number']:02d}_{prod['type']}_M{prod.get('monitoringNumber') or 0}"
            imagen = (prod.get("images") or [{}])[0]
            descripcion = f"{nombre} ({aoi['name']}, {imagen.get('sensorName')} {imagen.get('acquisitionTime')})"
            if not prod.get("downloadPath"):
                print(f"{descripcion}: sin URL de descarga, se omite")
                continue
            if (args.salida / nombre).exists():
                print(f"{descripcion}: ya descargado")
                continue
            zipfile.ZipFile(io.BytesIO(descargar(prod["downloadPath"]))).extractall(args.salida / nombre)
            print(f"{descripcion}: descargado")


if __name__ == "__main__":
    main()
