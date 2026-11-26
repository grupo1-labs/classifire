"""R33 reglas: precalcula las máscaras de SAM 2 de una batería (una por carpeta) en orden inverso, para que el arnés
las encuentre en disco. Usa el mismo cerrojo que `candidatas.sam2`, así que puede correr a la vez que `arnes.py medir`.

Uso (MINIPC, desde backend/):
    R33_HILOS=3 nohup ../data/external/r33-vision/venv/bin/python ../research/prototipos/r33-vision-agua/reglas/precalcular.py oficial \
        > ../data/external/r33-vision/logs/reglas-precalcular-oficial.log 2>&1 &
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import candidatas as C  # noqa: E402

bateria = sys.argv[1]
specs = [s for s in C.arnes.casos_de(bateria) if s["escala"] is None]
for i, spec in enumerate(reversed(specs), 1):
    t = time.perf_counter()
    caso, _, _ = C.arnes.preparar(spec)
    info = C.sam2(caso)[2]
    print(f"[{i}/{len(specs)}] {spec['id']} {time.perf_counter() - t:.1f} s (inferencia {info['segundos']} s, "
          f"{info['masas']} masas)", flush=True)
