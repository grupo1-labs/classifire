"""Desglose sin perfilador: tiempos inclusivos (pared) de funciones clave, envolviéndolas, sobre la CLI real.

Uso: uv run python desglose.py <tc> <swir> <out>
"""

import functools
import json
import sys
import threading
import time
from collections import defaultdict

import numpy as np
from skimage import measure as skm_mod

import wildfire.core.analysis as A
import wildfire.core.detectors.active_fire as AF
import wildfire.core.detectors.burned_area as BA
import wildfire.core.detectors.smoke as SM
import wildfire.core.measures as M
import wildfire.core.measures.vectorize as V
import wildfire.inputs.png_pair as PP
import wildfire.pipeline as P
from wildfire import cli

acc: dict[str, float] = defaultdict(float)
calls: dict[str, int] = defaultdict(int)
lock = threading.Lock()
zone_log: list[tuple[str, tuple[int, int], int, float]] = []
current_layer = ["?"]


def timed(name, fn):
    @functools.wraps(fn)
    def wrapper(*a, **k):
        t = time.perf_counter()
        try:
            return fn(*a, **k)
        finally:
            with lock:
                acc[name] += time.perf_counter() - t
                calls[name] += 1

    return wrapper


def patch(mod, attr, name=None):
    setattr(mod, attr, timed(name or f"{mod.__name__.split('.')[-1]}.{attr}", getattr(mod, attr)))


# lectura y escena
patch(PP, "decode")
patch(PP, "prepare_pair")
patch(PP, "_with_bands")
patch(PP, "invert")
patch(PP, "clip_masks")
# detectores
for det in (AF.ActiveFire if hasattr(AF, "ActiveFire") else None,):
    pass
patch(BA, "_fill_overlay")
patch(BA, "_components")
patch(BA, "_far_from_main_fire")
patch(BA, "_close")
patch(BA, "_without_char")
# medidas
patch(M, "area_range")
patch(M, "find_components")
patch(M, "perimeter")
patch(M, "to_coordinates")
patch(M, "_zones")
patch(M, "_intensity")
patch(M, "bounding_box")
patch(V, "_drop_collinear")
patch(V, "_polygons")
patch(P, "write_analysis")

# find_contours por zona, con tamaño y número de anillos
_orig_fc = skm_mod.find_contours


def fc(img, *a, **k):
    t = time.perf_counter()
    out = _orig_fc(img, *a, **k)
    dt = time.perf_counter() - t
    with lock:
        acc["skimage.find_contours"] += dt
        calls["skimage.find_contours"] += 1
        zone_log.append((current_layer[0], img.shape, len(out), dt))
    return out


V.skm.find_contours = fc  # type: ignore[attr-defined]

_orig_mtp = M.mask_to_polygons


def mtp(zone, origin):
    t = time.perf_counter()
    out = _orig_mtp(zone, origin)
    with lock:
        acc["mask_to_polygons"] += time.perf_counter() - t
        calls["mask_to_polygons"] += 1
    return out


M.mask_to_polygons = mtp

# medida por capa
_orig_measure = A.measure
layer_t: dict[str, float] = {}
layer_info: dict[str, dict] = {}


def measure(detection, scene):
    kind = getattr(detection, "kind", None)
    # la capa la sabemos por el orden del registro
    name = ["active_fire", "burned_area", "smoke"][len(layer_t)]
    current_layer[0] = name
    t = time.perf_counter()
    out = _orig_measure(detection, scene)
    layer_t[name] = time.perf_counter() - t
    box = V.bounding_box(detection.mask, margin=1)
    layer_info[name] = {
        "crop": None if box is None else (box[0].stop - box[0].start, box[1].stop - box[1].start),
        "pixels": int(np.count_nonzero(detection.mask)),
        "rings": sum(len(p) for f in out.contours.pixel.features for p in f.geometry.coordinates),
        "vertices": sum(len(r) for f in out.contours.pixel.features for p in f.geometry.coordinates for r in p),
        "features": len(out.contours.pixel.features),
    }
    return out


A.measure = measure

# detectores por capa
det_t: dict[str, float] = {}
_orig_check = A.check_requirements


tc, sw, out = sys.argv[1:4]
t0 = time.perf_counter()
cli.main(["analyze", tc, sw, "--date", "2026-07-26", "-o", out])
wall = time.perf_counter() - t0
timings = json.load(open(f"{out}/analysis.json"))["timings"]
print(f"\nwall main(): {wall:.2f} s; timings: " + ", ".join(f"{k} {v:.2f}" for k, v in timings.items()))
print("\nFunción (inclusivo, pared)                 llamadas   s")
for k, v in sorted(acc.items(), key=lambda kv: -kv[1]):
    print(f"  {k:42s} {calls[k]:6d} {v:7.3f}")
print("\nmeasure() por capa:")
for k, v in layer_t.items():
    print(f"  {k:12s} {v:6.3f} s  {layer_info[k]}")
print("\nfind_contours por zona (capa, forma del recorte, anillos, s):")
for z in zone_log:
    print(f"  {z[0]:12s} {str(z[1]):16s} {z[2]:7d} {z[3]:6.3f}")
