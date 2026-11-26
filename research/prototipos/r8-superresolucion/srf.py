# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4", "pystac-client>=0.8"]
# ///
"""R08: respuesta espectral (SRF), E0 y ángulos de las bandas de 10 m de la pasada del 24 jul
(S2C), sacados de los XML del L1C. R03 solo guardó B8A, B11 y B12; aquí se reutiliza su lector.

Uso (desde la raíz del repo):
    uv run research/prototipos/r8-superresolucion/srf.py    # ~5 s, solo los 2 XML

Escribe srf_2026-07-24_S2C.json junto a este archivo (pequeño, para no depender de la red).
"""

import json
import sys
import tempfile
import urllib.request
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "r3-intensidad"))
import descargar_l1c as l1c  # noqa: E402

ESCENA = Path("data/external/sentinel2/sierra-oeste-2026/2026-07-24_S2C")
# Nombre -> bandId del XML (B8A es el 8)
l1c.BANDAS = {"B02": "1", "B03": "2", "B04": "3", "B08": "7", "B8A": "8", "B11": "11", "B12": "12"}


def main():
    item = l1c.item_l1c(ESCENA)
    base = l1c.https(item.assets["swir22"].href).rsplit("/", 1)[0]
    info = json.loads(urllib.request.urlopen(f"{base}/productInfo.json").read())
    raiz = base.split("/tiles/")[0]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        md = l1c.metadatos(l1c.bajar(l1c.https(item.assets["granule_metadata"].href), tmp / "tesela.xml"),
                           l1c.bajar(f"{raiz}/{info['path']}/metadata.xml", tmp / "producto.xml"))
    md.update(item=item.id, producto=info["name"], tesela=l1c.TESELA)
    salida = AQUI / f"srf_{ESCENA.name}.json"
    salida.write_text(json.dumps(md, indent=1, ensure_ascii=False))
    print(salida, {b: (v["srf_nm"], v["E0"]) for b, v in md["bandas"].items()})


if __name__ == "__main__":
    main()
