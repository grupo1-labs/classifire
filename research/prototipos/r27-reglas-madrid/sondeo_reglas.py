"""El sondeo del 14 oct (`sondeo-14oct/sondeo.py`) con las reglas de la noche aplicadas: reparte lo que marca el
área quemada por su explicación (incendio ajeno, EMS, WorldCover…) en el control del 16 jul y el 24 jul
(`png-lineal`, 20 m), hoy, tras R19 + R22 y tras R17 + R19 + R22 (para ver la orilla).

Uso (desde backend/): uv run python ../research/prototipos/r27-reglas-madrid/sondeo_reglas.py
"""

import sys
from pathlib import Path
from types import SimpleNamespace

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(AQUI / "sondeo-14oct"))
import banco  # noqa: E402
import sondeo  # noqa: E402

detectar_hoy = sondeo.detect


def con(reglas):
    def detect(scene):
        dets = detectar_hoy(scene)
        c = banco.analizar(scene, {k: v for k, v in dets.items() if hasattr(v, "mask")})
        dets["burned_area"] = SimpleNamespace(mask=banco.secuencia(c, reglas).mask)
        return dets

    return detect


for nombre, reglas in (
    ("hoy", None),
    ("R19 + R22", ["R19", "R22"]),
    ("R17 + R19 + R22", ["R17", "R19", "R22"]),
):
    print(f"\n######## {nombre}")
    sondeo.detect = detectar_hoy if reglas is None else con(reglas)
    sondeo.case("sierra-oeste-2026-07-16")
    sondeo.case("sierra-oeste-2026-07-24", products=["AOI03_DEL_M0"])
