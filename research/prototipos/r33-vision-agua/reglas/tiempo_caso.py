"""R33 reglas: los segundos de las candidatas en un caso a su tamaño real (sin ampliar), inferencia incluida.

Complementa `arnes.py tiempo` (que amplía a 9930×6141) sin escribir en la caché de R32.
Uso (MINIPC, desde backend/):
    R33_SIN_CACHE=1 R33_HILOS=4 ../data/external/r33-vision/venv/bin/python ../research/prototipos/r33-vision-agua/reglas/tiempo_caso.py \
        sierra 24jul/cb-por-defecto-jpg sam2-agua-oscura sam2-agua
"""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import candidatas as C  # noqa: E402
import comun  # noqa: E402  (r17-orillas, en el path por candidatas)

assert os.environ.get("R33_SIN_CACHE") == "1", "sin R33_SIN_CACHE=1 la máscara sale del disco y no se mide la inferencia"
bateria, caso_id, nombres = sys.argv[1], sys.argv[2], sys.argv[3:]
spec = next(s for s in C.arnes.casos_de(bateria) if s["id"] == caso_id and s["escala"] is None)
caso, _, _ = C.arnes.preparar(spec)
t = time.perf_counter()
comun.cadena(caso.scene, caso.fuego)
print(f"{caso_id} {caso.forma[1]}×{caso.forma[0]} sin escala, {C.HILOS} hilos: F1 sin ganchos {time.perf_counter() - t:.1f} s")
for nombre in nombres:
    t = time.perf_counter()
    ganchos, _ = C.arnes._a_ganchos(C.candidatas()[nombre](caso), caso)
    s_fab = time.perf_counter() - t
    crono = C.arnes._Cronometro()
    comun.cadena(caso.scene, caso.fuego, **crono.envolver(ganchos))
    info = C._MEMO[next(iter(C._MEMO))][2]
    print(f"| {nombre} | fábrica {s_fab:.2f} s (SAM 2 {info['segundos']} s, {info['masas']} masas) | ganchos {crono.s:.2f} s "
          f"| total {s_fab + crono.s:.2f} s |", flush=True)
