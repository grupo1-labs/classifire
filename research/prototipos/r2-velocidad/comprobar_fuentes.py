# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio"]
# ///
"""Contraste R15 de tiempos, paralaje y FRP con las API primarias, sin guardar descargas.

    uv run research/prototipos/r2-velocidad/comprobar_fuentes.py
"""

import json
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as XML
from datetime import datetime
from pathlib import Path

import numpy as np
import rasterio

RAIZ = Path(__file__).resolve().parents[3]


def leer_url(url):
    with urllib.request.urlopen(url, timeout=30) as respuesta:
        return respuesta.read(3_000_000)


def principal():
    inicio = time.monotonic()
    escenas = RAIZ / "data/external/sentinel2/sierra-oeste-2026"
    horas, vectores = {}, []
    with rasterio.open(escenas / "2026-07-26_S2B/bandas.tif") as imagen:
        este, norte = imagen.xy(1200, 2500)
    for satelite in ("S2B", "S2A"):
        productos = json.loads((escenas / f"2026-07-26_{satelite}/metadatos.json").read_text())["productos"]
        for producto in productos:
            tesela = producto["tesela"].split("-")[1]
            url = ("https://e84-earth-search-sentinel-data.s3.us-west-2.amazonaws.com/"
                   f"sentinel-2-c1-l2a/{tesela[:2]}/{tesela[2]}/{tesela[3:]}/2026/7/{producto['id']}/metadata.xml")
            arbol = XML.fromstring(leer_url(url))
            hora = datetime.fromisoformat(arbol.find(".//SENSING_TIME").text)
            horas[satelite, tesela] = hora
            diferencia = (hora - datetime.fromisoformat(producto["hora_utc"])).total_seconds()
            print(satelite, tesela, hora.isoformat(), "diferencia JSON (s)", diferencia)
            if tesela != "30TUK":
                continue
            origen = arbol.find('.//Geoposition[@resolution="20"]')
            angulos = []
            for rejilla in arbol.findall('.//Viewing_Incidence_Angles_Grids[@bandId="12"]'):
                paso = float(rejilla.find("Zenith/COL_STEP").text)
                fila = round((float(origen.find("ULY").text) - norte) / paso)
                columna = round((este - float(origen.find("ULX").text)) / paso)
                valores = [np.array([list(map(float, nodo.text.split())) for nodo in
                           rejilla.findall(f"{eje}/Values_List/VALUES")])[fila, columna]
                           for eje in ("Zenith", "Azimuth")]
                if np.isfinite(valores).all():
                    angulos.append(valores)
            cenit, acimut = np.deg2rad(np.mean(angulos, axis=0))
            vectores.append(np.tan(cenit) * np.array([np.sin(acimut), np.cos(acimut)]))
    for tesela in ("30TUK", "30TVK", "30TUL", "30TVL"):
        print(tesela, "Δt XML (s)", (horas["S2A", tesela] - horas["S2B", tesela]).total_seconds())
    paralaje = vectores[0] - vectores[1]
    print("Paralaje S2A−S2B por metro de altura: E, N, módulo", *paralaje, np.linalg.norm(paralaje))
    for dia in (24, 26):
        parametros = dict(SERVICE="WMS", VERSION="1.1.1", REQUEST="GetFeatureInfo", LAYERS="mtg_fd:frp",
                          QUERY_LAYERS="mtg_fd:frp", STYLES="", SRS="EPSG:4326", BBOX="-4.95,40.15,-4.05,40.60",
                          WIDTH=18, HEIGHT=9, X=9, Y=4, INFO_FORMAT="application/json", FEATURE_COUNT=1000,
                          TIME=f"2026-07-{dia}T11:10:00Z")
        url = "https://view.eumetsat.int/geoserver/wms?" + urllib.parse.urlencode(parametros)
        datos = json.loads(leer_url(url))
        pixeles = [elemento["properties"] for elemento in datos["features"]]
        pixeles = [p for p in pixeles if -4.95 <= p["Lon"] <= -4.05 and 40.15 <= p["Lat"] <= 40.60]
        print(dia, "jul MTG-FCI", len(pixeles), "píxeles", sum(p["FRP"] for p in pixeles), "MW")
        time.sleep(3)
    print("Tiempo (s)", round(time.monotonic() - inicio, 2))


if __name__ == "__main__":
    principal()
