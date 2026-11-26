"""`recuperar_borde` en el camino más probable del jueves: una imagen recortada y reescalada (24,2 m/px reales)
analizada sin escala, así que F1 y la regla usan la escala que supone F1 (aquí, 60 m/px). En las tres fechas con
verdad de la misma adquisición.

uv run --project backend python -W ignore research/prototipos/r23-omision/sin_escala.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import comun
from reglas import recuperar_borde

res = {}
for fecha in ("24jul", "26jul", "23jul"):
    c, v = comun.caso(fecha, "recorte-sin-escala"), comun.verdad(fecha, "recorte-sin-escala")
    nueva = recuperar_borde(c.quemado, c.nbr, c.suma, c.dominio, c.escala_m)
    r = comun.comparar(c.quemado, nueva, c, v)
    res[fecha] = {"escala_supuesta_m": c.escala_m, "lado_real_m": round(comun._lado_m(c.malla), 2)} | {
        k: round(x, 4) for k, x in r.items()}
    print(fecha, json.dumps(res[fecha]), flush=True)
    comun.pide_memoria()
(Path(__file__).parent / "sin_escala.json").write_text(json.dumps(res, indent=1))
