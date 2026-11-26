"""R33 reglas: el coste de SAM 2 de cada máscara guardada (segundos, masas sembradas, forma, hilos) → JSONL y resumen.

Uso (MINIPC, donde están las máscaras; cualquier python con numpy):
    python3 ../research/prototipos/r33-vision-agua/reglas/inferencias.py > ../research/prototipos/r33-vision-agua/reglas/resultados/inferencias.jsonl
"""
import json
import sys
from pathlib import Path

import numpy as np

MASCARAS = Path(__file__).resolve().parents[4] / "data/external/r33-vision/mascaras/reglas"

filas = []
for ruta in sorted(MASCARAS.glob("*.npz")):
    if ".tmp" in ruta.name:
        continue
    info = json.loads(str(np.load(ruta)["info"]))
    filas.append(dict(clave=ruta.stem, **info))
    print(json.dumps(filas[-1], ensure_ascii=False))
s = np.array([f["segundos"] for f in filas])
m = np.array([f["masas"] for f in filas])
if len(s):
    por = s[m > 0] / m[m > 0]
    print(f"{len(s)} máscaras: segundos mediana {np.median(s):.1f}, p90 {np.percentile(s, 90):.1f}, máx {s.max():.1f}; "
          f"masas mediana {np.median(m):.0f}, máx {m.max()}; s por masa mediana {np.median(por):.2f}", file=sys.stderr)
