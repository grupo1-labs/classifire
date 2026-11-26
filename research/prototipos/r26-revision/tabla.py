"""R26: resumen de medir.py. Por regla y grupo (muestra, nueva = 23 jul, fuera, control, render):
peor % de lo real que marca la cadena (el denominador de R05 §4 (b)), dónde, y ha de falso positivo seguro quitadas.

Uso: python3 research/prototipos/r26-revision/tabla.py data/external/r26-revision/{a,b}.jsonl [--json salida.json]
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

CRITERIO = 1.0

filas = [json.loads(linea) for f in sys.argv[1:] if f.endswith(".jsonl") for linea in Path(f).read_text().splitlines()]
salida = sys.argv[sys.argv.index("--json") + 1] if "--json" in sys.argv else None
RENDERS = {"gan-2.0", "gan-3.0", "swir-b8", "tc-cb-opt", "recorte"}

res = defaultdict(
    lambda: defaultdict(
        lambda: {
            "peor": (-1.0, ""),
            "lejos_ha": 0.0,
            "quitado_ha": 0.0,
            "real_ha": 0.0,
            "sobre_1": 0,
            "n": 0,
            "peor_aref": (-1.0, ""),
        }
    )
)
for f in filas:
    grupo = "render" if f["formato"] in RENDERS else f["grupo"]
    for n, v in f["reglas"].items():
        d = res[n][grupo]
        d["n"] += 1
        d["quitado_ha"] += v["quitado_ha"]
        d["lejos_ha"] += v["lejos_quitado_ha"]
        d["real_ha"] += v["real_perdido_ha"]
        d["sobre_1"] += v["real_perdido_pct"] > CRITERIO
        if v["real_perdido_pct"] > d["peor"][0]:
            d["peor"] = (v["real_perdido_pct"], f"{f['fecha']} {f['formato']}")
        if "ems_dia_perdido_pct_aref" in v and v["ems_dia_perdido_pct_aref"] > d["peor_aref"][0]:
            d["peor_aref"] = (v["ems_dia_perdido_pct_aref"], f"{f['fecha']} {f['formato']}")

GRUPOS = ("muestra", "nueva", "fuera", "control", "render")
print("| Regla | " + " | ".join(f"{g}: peor % (dónde) · >1 % · FP seguro quitado ha" for g in GRUPOS) + " |")
print("|---" * (len(GRUPOS) + 1) + "|")
for n in res:
    celdas = []
    for g in GRUPOS:
        d = res[n].get(g)
        if not d:
            celdas.append("—")
            continue
        celdas.append(f"{d['peor'][0]:.2f} % ({d['peor'][1]}) · {d['sobre_1']}/{d['n']} · {d['lejos_ha']:.0f}")
    print(f"| `{n}` | " + " | ".join(celdas) + " |")
if salida:
    Path(salida).write_text(
        json.dumps({n: {g: dict(v) for g, v in gs.items()} for n, gs in res.items()}, ensure_ascii=False, indent=1)
    )
