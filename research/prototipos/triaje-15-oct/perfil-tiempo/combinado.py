"""Pasada completa de la CLI: actual frente a dos cambios combinados (por monkeypatch, sin tocar el repo).

(a) invertir los renders por franjas de filas en 8 hilos (salida idéntica);
(b) medir cada capa en un hilo en cuanto su detector termina, solapándolo con el detector siguiente.

Uso: uv run python combinado.py <tc> <swir> <out_dir> <base|cand>
"""

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import wildfire.core.analysis as A
import wildfire.inputs.png_pair as PP
from wildfire import cli
from wildfire.core.detectors import REGISTRY

tc, sw, out, mode = sys.argv[1:5]
if mode == "cand":
    orig_invert = PP.invert

    def invert_par(render, channels, n=8):
        h = channels.shape[1]
        bounds = np.linspace(0, h, n + 1).astype(int)
        k = 3 if render == "cb_optimized" else len(channels)
        outs = [np.empty(channels.shape[1:], np.float32) for _ in range(k)]

        def work(i):
            sl = slice(bounds[i], bounds[i + 1])
            for o, r in zip(outs, orig_invert(render, channels[:, sl]), strict=True):
                o[sl] = r

        with ThreadPoolExecutor(n) as ex:
            list(ex.map(work, range(n)))
        return outs

    PP.invert = invert_par

    pool = ThreadPoolExecutor(3)
    futures = {}
    orig_measure = A.measure
    for det in REGISTRY:
        cls = type(det)
        orig_detect = cls.detect

        def detect(self, scene, ctx, _orig=orig_detect):
            result = _orig(self, scene, ctx)
            if hasattr(result, "mask"):
                futures[id(result)] = pool.submit(orig_measure, result, scene)
            return result

        cls.detect = detect
    A.measure = lambda detection, scene: futures[id(detection)].result()

t0 = time.perf_counter()
cli.main(["analyze", tc, sw, "--date", "2026-07-26", "-o", out])
t = json.load(open(f"{out}/analysis.json"))["timings"]
print(mode, "timings:", {k: round(v, 2) for k, v in t.items()})
