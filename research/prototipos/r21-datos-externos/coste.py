"""R21: lo que costaría en el producto llevar las capas guardadas a la malla del análisis y aplicar las reglas.

Sin detectores ni EMS: solo `medir.capas` (EFFIS, focos, GSW y WorldCover en la malla) y las dos reglas, sobre la
malla de 20 m y la de 60 m de la Sierra Oeste. Tres pasadas; se da la menor (máquina compartida).

Uso: cd backend && uv run python ../research/prototipos/r21-datos-externos/coste.py
"""

import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np

import medir
import reglas
from tests.acceptance import r09_ref

for formato in ("png-lineal", "cb-por-defecto-60m"):
    T, crs, forma = r09_ref.case_grid(medir.CASOS / medir.ESCENAS["24jul"][0] / formato)
    nada = np.zeros(forma, bool)
    quemado = np.ones(forma, bool)
    t_capas, t_reglas = [], []
    for _ in range(3):
        t0 = time.perf_counter()
        cp = medir.capas("sierra-oeste", datetime(2026, 7, 24, tzinfo=timezone.utc), T, str(crs), forma, nada)
        t1 = time.perf_counter()
        reglas.cicatrices_anteriores(quemado, cp["anio_effis"], cp["este"], cp["anio"])
        reglas.agua_gsw(quemado, cp["occ"], 10)
        reglas.etiquetas(forma, cp["este_ajeno"], cp["anio_effis"], cp["anio"], cp["foco_reciente_ajeno"],
                         cp["foco_anterior"], cp["occ"])
        t_capas.append(t1 - t0)
        t_reglas.append(time.perf_counter() - t1)
    print(f"{formato} {forma}: capas {min(t_capas):.2f} s, reglas y etiquetas {min(t_reglas):.2f} s")
