# /// script
# dependencies = ["pystac-client>=0.8"]
# ///
"""Escenas Sentinel-2 L2A de Earth Search en la caja de cada activación EMS, en torno a la fecha de cada par."""
from pystac_client import Client

STAC = "https://earth-search.aws.element84.com/v1"
CASOS = {
    # caja de la activación EMS (O, S, E, N) y fechas
    "niebla (EMSR913)": ((-6.843, 37.335, -6.247, 37.697), "2026-07-20/2026-08-12"),
    "la-mierla (EMSR898)": ((-3.278, 40.905, -2.6, 41.359), "2026-07-05/2026-07-25"),
}
cat = Client.open(STAC)
for nombre, (bbox, fechas) in CASOS.items():
    items = cat.search(collections=["sentinel-2-c1-l2a"], bbox=bbox, datetime=fechas).item_collection()
    print("==", nombre, len(items))
    for it in sorted(items, key=lambda i: i.datetime):
        p = it.properties
        print(f"  {it.datetime.isoformat()[:19]} {p.get('platform')} {p.get('grid:code')} nubes={p.get('eo:cloud_cover'):.1f} id={it.id}")
