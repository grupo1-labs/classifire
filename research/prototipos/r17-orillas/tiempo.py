"""Lo que añade cada regla al tiempo de la cadena: mínimo de 5 pasadas (medir.py da tiempos de una pasada, con
otras sesiones cargando la máquina). Uso: tiempo.py 24jul:png-lineal 8ago:png-lineal …"""
import json
import sys
import time

import comun
import medir

REGLAS = {"orilla_de_agua": medir.ganchos_orilla_de_agua,  # una fábrica: su memo no se reutiliza entre pasadas
          "E60+B": lambda: medir.REGLAS["E60+B"], "D40+B": lambda: medir.REGLAS["D40+B"]}
res = {}
for fecha, entrada in (a.split(":") for a in sys.argv[1:]):
    c = comun.cargar(fecha, entrada)

    def mejor(fabrica=dict):
        ts = []
        for _ in range(5):
            g = fabrica()
            t = time.perf_counter()
            comun.cadena(c.scene, c.fire, **g)
            ts.append(time.perf_counter() - t)
        return min(ts)

    base = mejor()
    res[f"{fecha} {entrada}"] = {"base_s": round(base, 3)} | {n: round(mejor(f) - base, 3) for n, f in REGLAS.items()}
    print(fecha, entrada, json.dumps(res[f"{fecha} {entrada}"]), flush=True)
(comun.AQUI / "tiempo.json").write_text(json.dumps(res, indent=1))
