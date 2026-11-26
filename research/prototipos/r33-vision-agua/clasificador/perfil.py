"""R33, clasificador: reparte el tiempo de la candidata entre los rasgos y el modelo, en un caso de diseño (Sierra
Oeste) reescalado por vecino más próximo al tamaño pedido. Uso, en el minipc, desde backend/ (venv de R33):
  ../data/external/r33-vision/venv/bin/python ../research/prototipos/r33-vision-agua/clasificador/perfil.py [ancho alto]
"""
import sys
import time
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI), str(AQUI.parents[1] / "r32-agua-externa/arnes")]
import arnes  # noqa: E402
import candidatas as C  # noqa: E402
from rasgos import agua_propia, rasgos  # noqa: E402

spec = next(s for s in arnes.casos_de("sierra") if s["id"] == "24jul/cb-por-defecto-jpg" and s["escala"] is None)
caso, _, _ = arnes.preparar(spec)
visto = {}


def mirar(b, q):
    visto["b"], visto["q"] = b, q.copy()
    return np.zeros_like(q)


arnes.comun.cadena(caso.scene, caso.fuego, quitar_pixel=mirar)
b, q = visto["b"], visto["q"]
if len(sys.argv) > 2:  # reescalar como `arnes.tiempo`: misma extensión, píxeles más finos
    W, H = int(sys.argv[1]), int(sys.argv[2])
    h, w = q.shape
    fy, fx = (np.arange(H) * h // H), (np.arange(W) * w // W)
    b = {k: (v[np.ix_(fy, fx)] if isinstance(v, np.ndarray) and v.shape == (h, w) else v) for k, v in b.items()}
    q = q[np.ix_(fy, fx)]
m = C.modelo()
t0 = time.perf_counter()
agua = agua_propia(b)
donde = q & b["valid"]
X = rasgos(b, q, donde, agua)
t1 = time.perf_counter()
p = m.predict_proba(X)[:, 1]
t2 = time.perf_counter()
print(f"{q.shape[1]}x{q.shape[0]}: q {int(donde.sum())} px ({donde.mean() * 100:.1f} %); rasgos {t1 - t0:.2f} s; "
      f"modelo {t2 - t1:.2f} s; orilla o vaso (≥ 0,97) {int((p >= 0.97).sum())} px")
