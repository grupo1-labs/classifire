# /// script
# requires-python = ">=3.11"
# dependencies = ["pystac-client>=0.8"]
# ///
"""Lista las escenas Sentinel-2 L2A de Earth Search alrededor de cada incendio de incendios.json: de 25 días antes
a 12 después del inicio, con la nubosidad de cada tesela. Sirve para elegir la escena y el control.

Uso (desde la raíz del repo): uv run research/prototipos/r25-madrid/buscar_escenas.py [id ...]
"""

import json
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from pystac_client import Client

AQUI = Path(__file__).resolve().parent
DATOS = AQUI.parents[2] / "data/external/r25-madrid"
MARGEN_GRADOS = (0.04, 0.03)  # ~3,4 km en lon y lat a 40° N


def caja(inc):
    """Caja del incendio: la de sus polígonos de EFFIS, con margen."""
    cajas = [a["bbox"] for p in DATOS.glob("effis/effis-*.json") for a in json.loads(p.read_text())["results"]
             if a["id"] in inc["effis"]]
    o, s, e, n = min(c[0] for c in cajas), min(c[1] for c in cajas), max(c[2] for c in cajas), max(c[3] for c in cajas)
    return [round(o - MARGEN_GRADOS[0], 3), round(s - MARGEN_GRADOS[1], 3), round(e + MARGEN_GRADOS[0], 3),
            round(n + MARGEN_GRADOS[1], 3)]


def main():
    incendios = json.loads((AQUI / "incendios.json").read_text())["incendios"]
    pedidos = set(sys.argv[1:])
    cat = Client.open("https://earth-search.aws.element84.com/v1")
    for inc in incendios:
        if pedidos and inc["id"] not in pedidos:
            continue
        bbox, d0 = caja(inc), date.fromisoformat(inc["inicio"])
        rango = f"{d0 - timedelta(days=25)}/{d0 + timedelta(days=12)}"
        items = cat.search(collections=["sentinel-2-c1-l2a"], bbox=bbox, datetime=rango).item_collection()
        grupos = defaultdict(list)
        for it in items:
            grupos[(it.datetime.date().isoformat(), it.properties["platform"])].append(it)
        print(f"== {inc['id']} bbox {bbox} inicio {d0}")
        for (dia, sat), g in sorted(grupos.items()):
            nubes = [round(it.properties.get("eo:cloud_cover", -1)) for it in g]
            vacio = [round(it.properties.get("s2:nodata_pixel_percentage", -1)) for it in g]
            print(f"  {dia} {sat}: {len(g)} teselas {[it.properties.get('grid:code') for it in g]} nubes {nubes} sin dato {vacio}")


if __name__ == "__main__":
    main()
