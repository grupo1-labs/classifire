"""Lo que tarda `recuperar_borde` sobre la escena entera (24 jul), a 20 y a 60 m: el mínimo de 5 pasadas, para que
una máquina ocupada no infle la cifra. El presupuesto del análisis entero es de 10 s (ADR 0007).

uv run --project backend python -W ignore research/prototipos/r23-omision/tiempo.py
"""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import comun
import reglas as R
from reglas import recuperar_borde

res = {}
for formato in ("png-lineal", "60m"):
    c = comun.caso("24jul", formato)
    veces = []
    for _ in range(5):
        t = time.perf_counter()
        recuperar_borde(c.quemado, c.nbr, c.suma, c.dominio, c.escala_m)
        veces.append(time.perf_counter() - t)
    # La caja no cambia el resultado: lo mismo que la regla sobre la escena entera
    entera = R.en_trozos_grandes(c.quemado, max(1, round(R.BORDE_TROZO_MIN_HA / c.ha)), R.borde_subpixel, c.nbr,
                                 c.suma, c.dominio, R.px(R.BORDE_RADIO_M, c.escala_m), 1, False, R.BORDE_FRACCION)
    assert (entera == recuperar_borde(c.quemado, c.nbr, c.suma, c.dominio, c.escala_m)).all()
    res[formato] = {"px": int(c.quemado.size), "min_s": round(min(veces), 3), "mediana_s": round(sorted(veces)[2], 3)}
    print(formato, res[formato], flush=True)
(Path(__file__).parent / "tiempo.json").write_text(json.dumps(res, indent=1))
