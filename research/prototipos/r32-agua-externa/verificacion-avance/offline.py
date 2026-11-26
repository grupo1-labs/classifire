"""R32, verificación: las dos zonas congeladas salen sin red, y cuánto tardan (portátil, mediana de 3).

Se ejecuta sin red (`unshare -rn`) y con HTTP(S)_PROXY a un puerto cerrado, desde backend/:
  HTTP_PROXY=http://127.0.0.1:9 HTTPS_PROXY=http://127.0.0.1:9 unshare -rn .venv/bin/python \
      ../research/prototipos/r32-agua-externa/verificacion-avance/offline.py madrid-avila
Usa la fábrica congelada (candidatas.py, sin tocarla) con un caso mínimo en la rejilla del registro, y la zona propia
de verificar.py para comparar.
"""
import json
import os
import socket
import statistics
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from rasterio.transform import Affine

AQUI = Path(__file__).resolve().parent
R32 = AQUI.parent
REPO = R32.parents[2]
sys.path[:0] = [str(AQUI), str(R32 / "reglas"), str(R32 / "fuentes-globales")]
import fuentes_globales as fg  # noqa: E402
import candidatas as C  # noqa: E402
import verificar as V  # noqa: E402

par = sys.argv[1]
s = socket.socket()
s.settimeout(2)
red = s.connect_ex(("8.8.8.8", 53))
reg = json.loads((R32 / "examen" / par / "registro.json").read_text())
T, crs, forma = Affine(*reg["transform"]), reg["crs"], tuple(reg["forma"])
fu = REPO / f"data/external/r32-agua/examen/avance-r32/fuentes/{par}"
fg.DESTINO = fu.parent  # solo en este proceso: la carpeta con la huella entera (como avance-r32)
caso = SimpleNamespace(crs=crs, T=T, forma=forma, sitio=par)
out = dict(par=par, red_connect_ex=red, proxies={k: os.environ.get(k) for k in ("HTTP_PROXY", "HTTPS_PROXY")},
           uptime=open("/proc/loadavg").read().split()[:3])
for nombre in ("gsw", "osm"):
    ts, z = [], None
    for _ in range(3):
        C._MEMO.clear()
        V._OSM.clear()
        t = time.perf_counter()
        z = C.zona(nombre, caso)  # el código congelado: fg.mascara(..., sitio=None)
        ts.append(time.perf_counter() - t)
    tm = []
    for _ in range(3):
        V._OSM.clear()
        t = time.perf_counter()
        mia = V.zona_gsw(fu / "gsw_max_extent.tif", T, crs, forma)[0] if nombre == "gsw" else V.zona_osm(fu / "osm.geojson", T, crs, forma)
        tm.append(time.perf_counter() - t)
    out[nombre] = dict(s_congelada=[round(x, 3) for x in ts], mediana_congelada=round(statistics.median(ts), 3),
                       s_mia=[round(x, 3) for x in tm], mediana_mia=round(statistics.median(tm), 3),
                       px=int(z.sum()), px_distintos_mia=int((z != mia).sum()),
                       ha=round(float(z.sum()) * reg["px_m"] ** 2 / 1e4, 1),
                       bytes_fuente=(fu / ("gsw_max_extent.tif" if nombre == "gsw" else "osm.geojson")).stat().st_size)
out["uptime_despues"] = open("/proc/loadavg").read().split()[:3]
print(json.dumps(out, indent=1))
(AQUI / "resultados").mkdir(exist_ok=True)
(AQUI / "resultados" / f"offline-{par}.json").write_text(json.dumps(out, indent=1))
