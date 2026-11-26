# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "rasterio>=1.4", "pillow>=10", "shapely>=2", "pyproj"]
# ///
"""Descarga referencias R06; conserva solo focos, días 24/26 y horas 09–14 UTC.

uv run research/prototipos/r6-humo/descargar.py
No descarga escenas ni usa credenciales. Sobrescribe solo datos de este prototipo.
"""

import io
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen, Request
import numpy as np
from PIL import Image
import rasterio
from pyproj import Transformer
from metodo import analizar_rgb

AQUI = Path(__file__).resolve().parent
DATOS = AQUI.parents[2] / "data/external"
URL_SONDEO = (
    "https://www.ncei.noaa.gov/data/integrated-global-radiosonde-archive/"
    "access/data-y2d/SPM00008221-data-beg2026.txt.zip"
)
URL_METEO = "https://historical-forecast-api.open-meteo.com/v1/forecast"


def recibir(url):
    with urlopen(Request(url, headers={"User-Agent": "R06-investigacion/1.0"}), timeout=45) as respuesta:
        return respuesta.read()


def focos():
    puntos = {}
    for dia, sat in ((24, "S2C"), (26, "S2A")):
        carpeta = DATOS / f"sentinel2/sierra-oeste-2026/2026-07-{dia}_{sat}"
        tc = np.asarray(Image.open(carpeta / "true_color.png").convert("RGB"))
        sw = np.asarray(Image.open(carpeta / "swir.png").convert("RGB"))
        r = analizar_rgb(tc, sw)
        with rasterio.open(carpeta / "bandas.tif") as s:
            transformar = Transformer.from_crs(s.crs, "EPSG:4326", always_xy=True)
            for p in r["plumas"]:
                x, y = (np.array(p["foco_xy"]) + 0.5) * r["paso"]
                lon, lat = transformar.transform(*(s.transform * (x, y)))
                nombre = f"{dia}jul_" + ("oeste" if x < s.width / 2 else "este")
                puntos[nombre] = {
                    "fecha": f"2026-07-{dia}",
                    "latitud": lat,
                    "longitud": lon,
                    "foco_xy_nativo": [float(x), float(y)],
                }
    return puntos


def recortar(respuesta, fecha):
    h = respuesta["hourly"]
    indices = [i for i, t in enumerate(h["time"]) if t[:10] == fecha and 9 <= int(t[11:13]) <= 14]
    return {k: respuesta[k] for k in ("latitude", "longitude", "elevation", "hourly_units") if k in respuesta} | {
        "hourly": {k: [v[i] for i in indices] for k, v in h.items()}
    }


def sondeos():
    bruto = recibir(URL_SONDEO)
    with zipfile.ZipFile(io.BytesIO(bruto)) as archivo:
        lineas = archivo.read(archivo.namelist()[0]).decode("ascii").splitlines()
    salida, actual = {}, None
    for linea in lineas:
        if linea.startswith("#"):
            ano, mes, dia, hora = [int(linea[a:b]) for a, b in ((13, 17), (18, 20), (21, 23), (24, 26))]
            actual = None
            if ano == 2026 and mes == 7 and dia in (24, 26) and hora == 12:
                actual = f"{dia}jul"
                salida[actual] = {"cabecera_igra": linea, "lanzamiento_utc": linea[27:31], "niveles": []}
        elif actual:
            presion, altura, direccion, velocidad = [
                int(linea[a:b]) for a, b in ((9, 15), (16, 21), (40, 45), (46, 51))
            ]
            if 45000 <= presion <= 100000 and direccion >= 0 and velocidad >= 0:
                salida[actual]["niveles"].append(
                    {
                        "presion_hpa": presion / 100,
                        "altura_m_snm": altura if altura >= 0 else None,
                        "direccion_desde_grados": direccion,
                        "velocidad_ms": velocidad / 10,
                        "registro_igra": linea,
                    }
                )
    if len(salida) != 2:
        raise RuntimeError("No se encontraron ambos sondeos de las 12 UTC")
    return {"url": URL_SONDEO, "estacion": "SPM00008221", "latitud": 40.4667, "longitud": -3.5556, "sondeos": salida}


def main():
    puntos = focos()
    salida = {"consultado_utc": datetime.now(timezone.utc).isoformat(), "puntos": puntos, "referencias": {}}
    variables = ["wind_speed_10m", "wind_direction_10m", "wind_gusts_10m"] + [
        f"{variable}_{nivel}hPa"
        for nivel in (850, 800, 700)
        for variable in ("wind_speed", "wind_direction", "geopotential_height")
    ]
    for nombre, punto in puntos.items():
        referencias = {}
        for modelo in ("ecmwf_ifs025", "gfs_seamless", "icon_seamless"):
            parametros = dict(
                latitude=round(punto["latitud"], 5),
                longitude=round(punto["longitud"], 5),
                start_date=punto["fecha"],
                end_date=punto["fecha"],
                models=modelo,
                hourly=",".join(variables),
                timezone="GMT",
                wind_speed_unit="kmh",
            )
            url = URL_METEO + "?" + urlencode(parametros)
            referencias[modelo] = {"url": url, **recortar(json.loads(recibir(url)), punto["fecha"])}
            print(nombre, modelo, "recibido", flush=True)
        for modelo in ("ecmwf_ifs", "era5", "meteofrance_arome_france_hd"):
            ruta = DATOS / f"propagacion/meteo_{modelo}.json"
            d = json.loads(ruta.read_text())
            cercano = min(
                d["puntos"],
                key=lambda p: (
                    (p["latitude"] - punto["latitud"]) ** 2 + ((p["longitude"] - punto["longitud"]) * 0.76) ** 2
                ),
            )
            referencias[modelo] = {
                "origen_local": f"data/external/propagacion/{ruta.name}",
                **recortar(cercano, punto["fecha"]),
            }
        salida["referencias"][nombre] = referencias
    salida["radiosondeo"] = sondeos()
    ruta = AQUI / "datos/referencias.json"
    ruta.parent.mkdir(exist_ok=True)
    ruta.write_text(json.dumps(salida, ensure_ascii=False, indent=2) + "\n")
    print(f"{ruta.name}: {ruta.stat().st_size} bytes", flush=True)


if __name__ == "__main__":
    main()
