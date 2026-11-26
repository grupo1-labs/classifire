"""R26: lo que tardan las reglas de la noche, solas y en serie, sobre la detección de F1 ya hecha (presupuesto del
análisis: < 10 s por par en un portátil). Mínimo de 3 pasadas, en el minipc compartido.

Uso: cd backend && uv run python ../research/prototipos/r26-revision/tiempo.py [fecha formato]
"""

import json
import sys
import time

import comun
import medir
import numpy as np

fecha, formato = sys.argv[1:3] if len(sys.argv) > 2 else ("26jul", "png-lineal")
c = comun.cargar(fecha, formato)
d = c.dets["burned_area"]
fire = c.dets["active_fire"].mask


def mejor(f, n=3):
    ts = []
    for _ in range(n):
        t0 = time.perf_counter()
        f()
        ts.append(time.perf_counter() - t0)
    return round(min(ts), 3)


res = {"forma": list(d.mask.shape)}
for nombre, f in medir.reglas_que_quitan(c, d.mask, d.level).items():
    res[nombre] = mejor(f)
res["r17_orilla_de_agua (cadena entera con ganchos)"] = mejor(
    lambda: comun.cadena(c.scene, fire, **comun.ganchos_r17())
)
res["cadena_sin_ganchos"] = mejor(lambda: comun.cadena(c.scene, fire))


def serie():
    m = comun.cadena(c.scene, fire, **comun.ganchos_r17())
    lv = np.where(m, d.level, 0).astype(d.level.dtype)
    for nombre in medir.SERIE:
        q = medir.reglas_que_quitan(c, m, lv)[nombre]()
        m &= ~q
        lv = np.where(m, lv, 0).astype(lv.dtype)


res["serie (cadena con R17 + R19, R20, R22, R18)"] = mejor(serie)
print(json.dumps(res, ensure_ascii=False, indent=1))
(comun.SALIDA / f"tiempo-{fecha}-{formato}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
