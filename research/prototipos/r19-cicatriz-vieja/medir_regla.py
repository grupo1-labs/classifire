"""R19: pasa `regla.trozos_viejos` por el área quemada final de cada caso y lo mide como R05.

Uso (desde backend/, después de datos.py y previa.py):
    uv run python ../research/prototipos/r19-cicatriz-vieja/medir_regla.py
Escribe resultados_regla.json con los umbrales ajustados en muestra (0,17 / 0,26: la validación) y
resultados_regla_final.json con los de `regla.py` (0,18 / 0,27: el mismo ajuste con las 8 fechas), y
resultados_regla_sin_escala.json con estos últimos en los casos analizados sin escala. Por caso:
ha quitadas por clase y por año de EFFIS, % de la referencia perdido (EMS en Sierra Oeste; EFFIS 2025 nuevo en
Tres Cantos) y el tiempo de la regla.
"""

import json
import sys
import time
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from previa import CLASES2
from regla import NIR_MIN, SWIR_MIN, trozos_viejos
from separar import cargar, casos

MUESTRA = ("07-16", "07-24", "07-26")
VALIDACION = (0.17, 0.26)  # evaluar.umbrales_medios con las fechas de muestra


def main(umbrales, nombre, sin_escala=False):
    res = {}
    for fecha, formato, p in casos(sin_escala):
        d = cargar(p)
        H, W = (int(x) for x in d["shape"])
        q = np.zeros((H, W), bool)
        b8a = np.zeros((H, W), np.float32)
        b12 = np.zeros((H, W), np.float32)
        r, c, m = d["r"].astype(int), d["c"].astype(int), d["final"]
        q[r[m], c[m]] = True
        b8a[r, c], b12[r, c] = d["B8A"], d["B12"]
        t0 = time.perf_counter()
        v = trozos_viejos(q, b8a, b12, *umbrales)
        seg = time.perf_counter() - t0
        quita = v[r, c] & m
        ha = float(d["px"]) ** 2 / 1e4
        cl, ems, ano = d["clase"], d["ems"], d["ano"]
        fila = {
            "muestra": fecha[-5:] in MUESTRA and fecha.startswith("sierra"),
            "final_ha": round(float(m.sum() * ha), 1),
            "quitado_ha": round(float(quita.sum() * ha), 1),
            "ref_ha": round(float((ems & m).sum() * ha), 1),
            "ref_perdido_ha": round(float((ems & quita).sum() * ha), 1),
            "ref_perdido_pct": round(100 * float((ems & quita).sum()) / max(int((ems & m).sum()), 1), 3),
            "por_clase": {k: [round(float((quita & (cl == i)).sum() * ha), 1), round(float((m & (cl == i)).sum() * ha), 1)]
                          for i, k in enumerate(CLASES2)},
            "viejo_por_ano": {str(y): [round(float((quita & (ano == y) & (cl == 1)).sum() * ha), 1),
                                       round(float((m & (ano == y) & (cl == 1)).sum() * ha), 1)]
                              for y in np.unique(ano[m & (cl == 1)]).tolist()},
            "segundos": round(seg, 2),
        }
        fila["fp_quitado_ha"] = round(sum(fila["por_clase"][k][0] for k in ("viejo", "otro", "futuro", "semanas")), 1)
        fila["fp_ha"] = round(sum(fila["por_clase"][k][1] for k in ("viejo", "otro", "futuro", "semanas")), 1)
        res[f"{fecha}__{formato}"] = fila
        print(f"{fecha} {formato:20s} final {fila['final_ha']:8.0f} quita {fila['quitado_ha']:6.0f} | viejo "
              f"{fila['por_clase']['viejo'][0]:5.0f}/{fila['por_clase']['viejo'][1]:5.0f} fp {fila['fp_quitado_ha']:5.0f}/"
              f"{fila['fp_ha']:5.0f} ajeno {fila['por_clase']['ajeno'][0]:4.0f} | ref -{fila['ref_perdido_ha']:5.0f} "
              f"({fila['ref_perdido_pct']:.2f} %) | {fila['viejo_por_ano']} | {seg:.2f} s", flush=True)
    (AQUI / nombre).write_text(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main(VALIDACION, "resultados_regla.json")
    main((NIR_MIN, SWIR_MIN), "resultados_regla_final.json")
    main((NIR_MIN, SWIR_MIN), "resultados_regla_sin_escala.json", sin_escala=True)
