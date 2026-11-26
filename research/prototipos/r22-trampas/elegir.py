# /// script
# requires-python = ">=3.11"
# dependencies = ["pystac-client>=0.8", "shapely>=2"]
# ///
"""Elige para cada sitio la escena Sentinel-2 L2A más despejada del verano de 2026 que lo cubre entero.

Uso: uv run research/prototipos/r22-trampas/elegir.py [AAAA-MM-DD/AAAA-MM-DD] > research/prototipos/r22-trampas/eleccion.json
La segunda escena por sitio (julio, fuera de muestra para las trampas) va a eleccion-julio.json.
(El del 15 oct se guardó así; volver a elegir puede dar otras escenas si Earth Search cambia.)
"""
import json
import sys
from pathlib import Path

from pystac_client import Client
from shapely.geometry import box, shape

sys.path.insert(0, str(Path(__file__).parent))
from sitios import SITIOS, bbox  # noqa: E402

STAC = "https://earth-search.aws.element84.com/v1"
VERANO = sys.argv[1] if len(sys.argv) > 1 else "2026-07-01/2026-09-15"  # julio aparte: 2026-07-01/2026-07-31

cat = Client.open(STAC)
eleccion = {}
for sitio, s in SITIOS.items():
    caja = box(*bbox(sitio))
    items = cat.search(collections=["sentinel-2-c1-l2a"], bbox=bbox(sitio), datetime=VERANO).item_collection()
    lo, hi = s.get("nubes", (0, 3))
    buenos = [it for it in items if shape(it.geometry).contains(caja) and lo <= it.properties["eo:cloud_cover"] <= hi]
    buenos.sort(key=lambda it: (abs(it.properties["eo:cloud_cover"] - (lo + hi) / 2) if lo else it.properties["eo:cloud_cover"], it.datetime))
    if not buenos:
        print(sitio, "sin escena", file=sys.stderr)
        continue
    # La más despejada; con nubes, la más cercana al centro del rango. Entre empates, la de agosto (más seco).
    agosto = [it for it in buenos[:8] if it.datetime.month == 8]
    it = agosto[0] if agosto and not lo else buenos[0]
    eleccion[sitio] = dict(fecha=it.datetime.date().isoformat(), id=it.id, nubes=it.properties["eo:cloud_cover"], bbox=bbox(sitio))
    print(sitio, eleccion[sitio], file=sys.stderr)
print(json.dumps(eleccion, indent=1))
