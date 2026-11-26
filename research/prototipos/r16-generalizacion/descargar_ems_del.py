"""Descarga solo los productos de delineación de EMS que usa R16 (scripts/descargar_ems.py baja la activación
entera, que en EMSR686 o EMSR837 son cientos de MB). Misma API y misma estructura de carpetas:
<salida>/<EMSR>/AOI<nn>_DEL_M<n>/.

Uso, desde la raíz del repo: python3 research/prototipos/r16-generalizacion/descargar_ems_del.py data/external/r16-generalizacion/ems
"""
import io
import json
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from incendios import INCENDIOS  # noqa: E402

API = "https://rapidmapping.emergency.copernicus.eu/backend/dashboard-api/public-activations/?code={}"
CABECERAS = {"User-Agent": "Mozilla/5.0"}


def descargar(url):
    for _ in range(10):
        with urllib.request.urlopen(urllib.request.Request(url, headers=CABECERAS), timeout=600) as r:
            datos = r.read()
        if b"throttled" not in datos[:200]:
            return datos
        time.sleep(30)
    raise RuntimeError(f"{url}: sigue limitado")


def main():
    salida = Path(sys.argv[1])
    for f in INCENDIOS:
        carpeta = salida / f["ems"]
        carpeta.mkdir(parents=True, exist_ok=True)
        act = json.loads(descargar(API.format(f["ems"])))["results"][0]
        (carpeta / "activacion.json").write_text(json.dumps(act, indent=2, ensure_ascii=False))
        for aoi in act["aois"]:
            for prod in aoi["products"]:
                nombre = f"AOI{aoi['number']:02d}_{prod['type']}_M{prod.get('monitoringNumber') or 0}"
                if nombre not in f["productos"] or (carpeta / nombre).exists():
                    continue
                zipfile.ZipFile(io.BytesIO(descargar(prod["downloadPath"]))).extractall(carpeta / nombre)
                print(f["ems"], nombre, "descargado", flush=True)


if __name__ == "__main__":
    main()
