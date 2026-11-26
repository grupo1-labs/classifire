# /// script
# requires-python = ">=3.11"
# dependencies = ["pystac-client>=0.8"]
# ///
"""Para cada incendio, las escenas Sentinel-2 L2A de Earth Search del día de EMS y las candidatas a
control (de 7 a 21 días antes), con su nubosidad. Solo consulta; no descarga."""
from datetime import date, timedelta

from pystac_client import Client

from incendios import INCENDIOS

cat = Client.open("https://earth-search.aws.element84.com/v1")
for f in INCENDIOS:
    d = date.fromisoformat(f["fecha"])
    rango = f"{d - timedelta(days=21)}/{d + timedelta(days=1)}"
    items = cat.search(collections=["sentinel-2-c1-l2a"], bbox=f["bbox"], datetime=rango).item_collection()
    por_dia = {}
    for it in items:
        k = (it.datetime.date().isoformat(), it.properties["platform"])
        por_dia.setdefault(k, []).append((it.properties["grid:code"], round(it.properties["eo:cloud_cover"], 1)))
    print("==", f["id"], f["fecha"])
    for k in sorted(por_dia):
        print("  ", k, por_dia[k])
