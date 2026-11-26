"""R32, verificación: el coste de las dos reglas congeladas, sin red, en el portátil (Ávila-Madrid, 9930 × 6141, sin
escala; mediana de 3, con la carga antes y después). Desde backend/:
  HTTP_PROXY=http://127.0.0.1:9 HTTPS_PROXY=http://127.0.0.1:9 unshare -rn .venv/bin/python \
      ../research/prototipos/r32-agua-externa/verificacion-avance/tiempo.py madrid-avila sin
Usa la fábrica congelada tal cual (candidatas.candidatas()[regla](caso)): lee la zona de la fuente guardada y da los
ganchos; luego la cadena de F1 con ellos. Compara con la cadena de F1 sin ganchos.
"""
import json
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
sys.path[:0] = [str(R32 / "reglas"), str(R32 / "fuentes-globales"), str(R32 / "examen")]
import candidatas as C  # noqa: E402
import examen as E  # noqa: E402
import fuentes_globales as fg  # noqa: E402

par, esc = sys.argv[1], sys.argv[2]
reg = E.registro(par)
fg.DESTINO = REPO / f"data/external/r32-agua/examen/avance-r32/fuentes"  # la huella entera, solo en este proceso
carga0 = open("/proc/loadavg").read().split()[:3]
t = time.perf_counter()
scene, dets, _, _ = E.escena(par, None if esc == "sin" else reg["px_m"])
t_carga = time.perf_counter() - t
fire = np.asarray(dets["active_fire"].mask, bool)
caso = SimpleNamespace(crs=reg["crs"], T=Affine(*reg["transform"]), forma=tuple(reg["forma"]), sitio=par, scene=scene,
                       fuego=fire)
out = dict(par=par, escala=esc, carga_par_y_detectores_s=round(t_carga, 2), uptime_antes=carga0)


def med(f, n=3):
    ts = []
    for _ in range(n):
        t = time.perf_counter()
        r = f()
        ts.append(time.perf_counter() - t)
    return [round(x, 2) for x in ts], round(statistics.median(ts), 2), r


out["f1"] = med(lambda: E.comun.cadena(scene, fire))[:2]
fab = C.candidatas()
for regla in ("gsw_quitar", "osm_quitar"):
    def leer(regla=regla):
        C._MEMO.clear()
        return fab[regla](caso)
    ts_leer, m_leer, g = med(leer)
    # ganchos nuevos en cada repetición (la zona ya leída queda en C._MEMO): el memo de los ganchos no se reutiliza
    ts_cad, m_cad, m = med(lambda regla=regla: E.comun.cadena(scene, fire, **fab[regla](caso)))
    out[regla] = dict(leer_zona_y_ganchos=[ts_leer, m_leer], cadena_con_regla=[ts_cad, m_cad])
out["uptime_despues"] = open("/proc/loadavg").read().split()[:3]
print(json.dumps(out, indent=1))
(AQUI / "resultados" / f"tiempo-{par}@{esc}.json").write_text(json.dumps(out, indent=1))
