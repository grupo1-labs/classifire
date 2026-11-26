"""R24: lo que tarda cada regla sobre la escena entera del 24 jul (png-lineal a 20 m), el mínimo de 3 pasadas.
La detección de F1 va aparte. cd backend && uv run python ../research/prototipos/r24-validacion/tiempo.py"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import banco

from wildfire.inputs import InputFile, load

for caso, escala in (("png-lineal", 20.0), ("cb-por-defecto-60m", 60.0)):
    c = banco.REPO / "data/external/casos/sierra-oeste-2026-07-24" / caso
    if not c.exists():
        c = banco.REPO / "data/external/r22-trampas/casos-so/sierra-oeste-2026_2026-07-24_S2C" / caso
    scene = load(
        [InputFile(p.name, p.read_bytes()) for p in (next(c.glob("true_color.*")), next(c.glob("swir.*")))],
        escala,
    )
    t = time.perf_counter()
    caso_, _ = banco.analizar(scene)
    det = time.perf_counter() - t
    res = {}
    for n, f in [("R17", lambda: banco.cadena(caso_, orilla=True))] + [
        (n, (lambda f=f: f(caso_, caso_.base))) for n, f in banco.REGLAS.items()
    ]:
        ts = []
        for _ in range(3):
            t = time.perf_counter()
            f()
            ts.append(time.perf_counter() - t)
        res[n] = round(min(ts), 2)
    t = time.perf_counter()
    banco.secuencia(caso_, ["R19", "R22", "R18p", "R23"])
    sec = time.perf_counter() - t
    print(caso, f"detección {det:.2f} s", res, f"R19+R22+R18p+R23 {sec:.2f} s", flush=True)
