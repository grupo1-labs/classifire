# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4"]
# ///
"""R21: guarda, para una caja, las fuentes abiertas sin cuenta que ponen nombre a lo ajeno al incendio principal.

- EFFIS, perímetros de área quemada (WFS `ms:modis.ba.poly`, 2016 en adelante, con fecha y municipio) y los
  de tiempo casi real de GWIS (`ms:nrt.ba.poly`, con fechas de inicio y fin).
- Focos térmicos: los de la temporada en curso (unos 12 meses) por el WFS de GWIS, por sensor; y, para los años
  cerrados, el archivo anual por país de FIRMS (VIIRS S-NPP, NOAA-20 y MODIS). Ninguno pide MAP_KEY.
- JRC Global Surface Water 1984-2021: `occurrence` (% de meses con agua), recortada a la caja.
- ESA WorldCover 2021 (10 m), recortado a la caja.

Todo se guarda en lon/lat, sin llevarlo a la malla de ninguna escena: lo hace quien lo use (medir.py).

Uso (desde la raíz del repo; ~1 min por caja):
    uv run research/prototipos/r21-datos-externos/descargar.py sierra-oeste
    uv run research/prototipos/r21-datos-externos/descargar.py tres-cantos --anios-firms 2025
    uv run research/prototipos/r21-datos-externos/descargar.py otra --caja -4.2 40.3 -3.9 40.5 --anios-firms 2025
Escribe data/external/r21-datos-externos/<nombre>/: effis_ba.geojson, gwis_nrt_ba.geojson, focos.csv,
gsw_occurrence.tif, worldcover.tif y fuentes.json (URL, hora de descarga y recuentos).
"""

import argparse
import csv
import io
import json
import math
import subprocess
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import rasterio
from rasterio.merge import merge
from rasterio.windows import from_bounds

SALIDA = Path("data/external/r21-datos-externos")
ZONAS = {  # las de scripts/descargar_escenas.py
    "sierra-oeste": (-4.95, 40.15, -4.05, 40.60),
    "tres-cantos": (-3.82, 40.54, -3.52, 40.72),
}
EFFIS_WFS = "https://maps.effis.emergency.copernicus.eu/{servicio}"
# El WFS de `effis` sirve el histórico de perímetros; el de `gwis`, los de tiempo casi real y los focos de la temporada.
CAPAS_BA = {"effis_ba.geojson": ("effis", "ms:modis.ba.poly"), "gwis_nrt_ba.geojson": ("gwis", "ms:nrt.ba.poly")}
CAPAS_FOCOS = {"VIIRS S-NPP": "ms:viirs.hs.suomi", "VIIRS NOAA-20": "ms:viirs.hs.n20", "VIIRS NOAA-21": "ms:viirs.hs.n21",
               "MODIS": "ms:modis.hs", "SLSTR": "ms:s3.hs"}
FIRMS = "https://firms.modaps.eosdis.nasa.gov/data/country/{p}/{a}/{p}_{a}_{pais}.csv"
FIRMS_PRODUCTOS = {"viirs-snpp": "VIIRS S-NPP", "viirs-jpss1": "VIIRS NOAA-20", "modis": "MODIS"}
GSW = "https://storage.googleapis.com/global-surface-water/downloads2021/occurrence/occurrence_{lon}_{lat}v1_4_2021.tif"
WORLDCOVER = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_{ns}{lat:02d}{ew}{lon:03d}_Map.tif"


def leer(url, intentos=12):
    """El WFS de EFFIS corta al azar la mitad de las respuestas (cuerpo vacío con su Content-Length) y da 502 de vez
    en cuando: se reintenta con un parámetro distinto cada vez, para que ninguna caché devuelva la respuesta rota."""
    for i in range(intentos):
        r = subprocess.run(["curl", "-sSf", "-m", "180", f"{url}&r21={i}{time.time_ns()}" if "?" in url else url],
                           capture_output=True)
        if r.returncode == 0:
            return r.stdout
        if i == intentos - 1:
            raise RuntimeError(f"{url}: {r.stderr.decode().strip()}")
        time.sleep(2)


def wfs(servicio, capa, caja):
    o, s, e, n = caja
    q = {"service": "WFS", "request": "GetFeature", "version": "1.1.0", "typename": capa,
         "bbox": f"{s},{o},{n},{e},EPSG:4326", "outputformat": "geojson"}  # WFS 1.1.0 en EPSG:4326: lat, lon
    url = EFFIS_WFS.format(servicio=servicio) + "?" + urllib.parse.urlencode(q, safe=":,")
    return url, json.loads(leer(url))


def teselas_gsw(caja):
    """Las teselas de 10° de GSW se nombran por su esquina noroeste: 10W_50N cubre 10 O-0 y 40 N-50 N."""
    o, s, e, n = caja
    return [GSW.format(lon=f"{abs(lo)}{'W' if lo < 0 else 'E'}", lat=f"{abs(la)}{'N' if la >= 0 else 'S'}")
            for la in range(math.ceil(s / 10) * 10, math.ceil(n / 10) * 10 + 10, 10) if la - 10 < n
            for lo in range(math.floor(o / 10) * 10, math.floor(e / 10) * 10 + 10, 10) if lo < e]


def teselas_worldcover(caja):
    """Las de WorldCover son de 3° y se nombran por su esquina suroeste."""
    o, s, e, n = caja
    return [WORLDCOVER.format(ns="N" if la >= 0 else "S", lat=abs(la), ew="E" if lo >= 0 else "W", lon=abs(lo))
            for la in range(math.floor(s / 3) * 3, math.ceil(n / 3) * 3, 3)
            for lo in range(math.floor(o / 3) * 3, math.ceil(e / 3) * 3, 3)]


def recortar(urls, caja, destino):
    """Mosaico de COG remotos recortado a la caja, en su malla lon/lat original."""
    fuentes = [rasterio.open("/vsicurl/" + u) for u in urls]
    try:
        datos, T = merge(fuentes, bounds=caja)
        perfil = fuentes[0].profile | {"driver": "GTiff", "height": datos.shape[1], "width": datos.shape[2],
                                       "transform": T, "compress": "deflate", "tiled": False}
        perfil.pop("blockxsize", None), perfil.pop("blockysize", None)
    finally:
        for f in fuentes:
            f.close()
    with rasterio.open(destino, "w", **perfil) as d:
        d.write(datos)
    return datos[0]


def focos_gwis(caja):
    filas, urls = [], []
    for sensor, capa in CAPAS_FOCOS.items():
        url, d = wfs("gwis", capa, caja)
        urls.append(url)
        for f in d["features"]:
            lon, lat = f["geometry"]["coordinates"][:2]
            filas.append({"fuente": "GWIS " + sensor, "hora_utc": f["properties"]["acq_at"].replace(" ", "T") + "+00:00",
                          "lat": lat, "lon": lon, "frp_mw": ""})
    return urls, filas


def focos_firms(caja, anios, pais):
    o, s, e, n = caja
    filas, urls = [], []
    for a in anios:
        for p, sensor in FIRMS_PRODUCTOS.items():
            url = FIRMS.format(p=p, a=a, pais=pais)
            try:
                texto = leer(url).decode()
            except Exception as err:  # el año en curso aún no está en el archivo
                print(f"FIRMS {p} {a}: {err}")
                continue
            urls.append(url)
            for r in csv.DictReader(io.StringIO(texto)):
                lat, lon = float(r["latitude"]), float(r["longitude"])
                if o <= lon <= e and s <= lat <= n:
                    h = r["acq_time"].zfill(4)
                    filas.append({"fuente": "FIRMS " + sensor, "hora_utc": f"{r['acq_date']}T{h[:2]}:{h[2:]}:00+00:00",
                                  "lat": lat, "lon": lon, "frp_mw": r["frp"]})
    return urls, filas


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("nombre", help="carpeta de salida; si es una zona conocida, su caja")
    p.add_argument("--caja", nargs=4, type=float, metavar=("OESTE", "SUR", "ESTE", "NORTE"))
    p.add_argument("--anios-firms", nargs="*", type=int, default=[],
                   help="años cerrados que pedir al archivo anual de FIRMS (la temporada en curso sale de GWIS)")
    p.add_argument("--pais", default="Spain", help="país del archivo anual de FIRMS")
    a = p.parse_args()
    caja = tuple(a.caja) if a.caja else ZONAS[a.nombre]
    out = SALIDA / a.nombre
    out.mkdir(parents=True, exist_ok=True)
    fuentes = {"caja": caja, "descargado": datetime.now(timezone.utc).isoformat(timespec="seconds")}

    for nombre, (servicio, capa) in CAPAS_BA.items():
        url, d = wfs(servicio, capa, caja)
        (out / nombre).write_text(json.dumps(d, ensure_ascii=False))
        fuentes[nombre] = {"url": url, "poligonos": len(d["features"])}

    urls, filas = focos_gwis(caja)
    urls_f, filas_f = focos_firms(caja, a.anios_firms, a.pais)
    with open(out / "focos.csv", "w", newline="") as f:
        w = csv.DictWriter(f, ["fuente", "hora_utc", "lat", "lon", "frp_mw"])
        w.writeheader()
        w.writerows(sorted(filas + filas_f, key=lambda r: r["hora_utc"]))
    fechas = sorted(r["hora_utc"] for r in filas + filas_f)
    fuentes["focos.csv"] = {"url": urls + urls_f, "focos": len(fechas), "desde": fechas[0] if fechas else None,
                            "hasta": fechas[-1] if fechas else None}

    occ = recortar(teselas_gsw(caja), caja, out / "gsw_occurrence.tif")
    fuentes["gsw_occurrence.tif"] = {"url": teselas_gsw(caja), "px_con_agua_alguna_vez": int(((occ > 0) & (occ <= 100)).sum())}
    wc = recortar(teselas_worldcover(caja), caja, out / "worldcover.tif")
    clases, n = np.unique(wc, return_counts=True)
    fuentes["worldcover.tif"] = {"url": teselas_worldcover(caja), "clases_px": dict(zip(map(int, clases), map(int, n)))}

    (out / "fuentes.json").write_text(json.dumps(fuentes, indent=1, ensure_ascii=False))
    print(json.dumps({k: v for k, v in fuentes.items() if k != "worldcover.tif"}, indent=1, ensure_ascii=False)[:1500])


if __name__ == "__main__":
    main()
