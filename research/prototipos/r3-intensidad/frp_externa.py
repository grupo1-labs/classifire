# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "h5py"]
# ///
"""R03: FRP independiente del infrarrojo medio (MWIR) junto a las pasadas de Sentinel-2, sin cuenta.

- Sentinel-3 SLSTR, producto NTC (1 km): FRP_in.nc de Planetary Computer, con su firma anónima.
- MTG-FCI (10 min): GetFeatureInfo anónimo del WMS de EUMETView (capa mtg_fd:frp).

Uso (desde la raíz del repo):
    uv run research/prototipos/r3-intensidad/frp_externa.py       # ~30 s
Escribe data/external/frp-externa/pixeles.csv con una fila por píxel de fuego de la zona.
"""

import csv
import json
import tempfile
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import h5py
import numpy as np

ZONA = (-4.95, 40.15, -4.05, 40.60)  # oeste, sur, este, norte: la de scripts/descargar_escenas.py
SALIDA = Path("data/external/frp-externa/pixeles.csv")
PC = "https://planetarycomputer.microsoft.com/api"
# Granos de SLSTR más cercanos a las pasadas de Sentinel-2 (S2C 24 jul 11:20; S2B/S2A 26 jul 11:10/11:20)
SLSTR = ["S3B_SL_2_FRP_20260724T105316_20260724T105616_0179_122_322_2160",
         "S3A_SL_2_FRP_20260726T104234_20260726T104534_0179_142_108_2340"]
MTG = ["2026-07-24T11:10:00Z", "2026-07-26T11:10:00Z"]  # barridos de las 11:18:41 UTC
T2000 = datetime(2000, 1, 1, tzinfo=timezone.utc)


def json_de(url):
    return json.load(urllib.request.urlopen(url, timeout=120))


def dentro(lon, lat):
    o, s, e, n = ZONA
    return (lon >= o) & (lon <= e) & (lat >= s) & (lat <= n)


def slstr(item_id, tmp):
    item = json_de(f"{PC}/stac/v1/collections/sentinel-3-slstr-frp-l2-netcdf/items/{item_id}")
    href = next(a["href"] for a in item["assets"].values() if a["href"].endswith("/FRP_in.nc"))
    firmado = json_de(f"{PC}/sas/v1/sign?href=" + urllib.parse.quote(href, safe=""))["href"]
    ruta = tmp / f"{item_id}.nc"
    urllib.request.urlretrieve(firmado, ruta)
    with h5py.File(ruta, "r") as f:
        lat, lon, frp, t = (f[k][...] for k in ("latitude", "longitude", "FRP_MWIR", "time"))
        valida = np.isfinite(frp) & (frp >= 0)
        for atributo in ("_FillValue", "missing_value"):
            for relleno in np.atleast_1d(f["FRP_MWIR"].attrs.get(atributo, [])):
                valida &= frp != relleno
    for i in np.flatnonzero(dentro(lon, lat) & valida):
        hora = T2000 + timedelta(microseconds=int(t[i]))
        yield {"fuente": "SLSTR " + item_id[:3], "hora_utc": hora.isoformat(timespec="seconds"),
               "lat": float(lat[i]), "lon": float(lon[i]), "frp_mw": float(frp[i])}


def mtg(slot):
    o, s, e, n = ZONA
    # Una malla de 18 × 9 px hace que el radio del clic cubra toda la zona
    q = {"SERVICE": "WMS", "VERSION": "1.1.1", "REQUEST": "GetFeatureInfo", "LAYERS": "mtg_fd:frp",
         "QUERY_LAYERS": "mtg_fd:frp", "STYLES": "", "SRS": "EPSG:4326", "BBOX": f"{o},{s},{e},{n}",
         "WIDTH": "18", "HEIGHT": "9", "X": "9", "Y": "4", "INFO_FORMAT": "application/json",
         "FEATURE_COUNT": "1000", "TIME": slot}
    for p in json_de("https://view.eumetsat.int/geoserver/wms?" + urllib.parse.urlencode(q))["features"]:
        p = p["properties"]
        if dentro(np.array(p["Lon"]), np.array(p["Lat"])):
            yield {"fuente": "MTG-FCI", "hora_utc": p["Datetime"].replace(" ", "T") + "+00:00",
                   "lat": p["Lat"], "lon": p["Lon"], "frp_mw": p["FRP"]}


def main():
    filas = []
    with tempfile.TemporaryDirectory() as tmp:
        for item_id in SLSTR:
            filas += list(slstr(item_id, Path(tmp)))
    for slot in MTG:
        filas += list(mtg(slot))
        time.sleep(3)  # el WMS responde 503 si se le llama más deprisa
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    with SALIDA.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)
    resumen = {}
    for r in filas:
        clave = (r["fuente"], r["hora_utc"][:16])
        n, mw = resumen.get(clave, (0, 0.0))
        resumen[clave] = (n + 1, mw + r["frp_mw"])
    for (fuente, hora), (n, mw) in sorted(resumen.items(), key=lambda kv: kv[0][1]):
        print(f"{hora} {fuente}: {n} píxeles, {mw:.0f} MW")
    print(f"-> {SALIDA}")


if __name__ == "__main__":
    main()
