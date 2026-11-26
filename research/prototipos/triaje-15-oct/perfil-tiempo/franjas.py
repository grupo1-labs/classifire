"""Prototipo de "medir por franjas": el measure() real sobre cada franja de filas con detección (separadas por
>= 3 filas vacías, cada una con su caja de columnas). Comprueba que área, horquilla, perímetro, áreas por nivel
y número de trozos salen iguales que con el recorte entero, y compara tiempos (mínimo de 5, alternando).

Uso: uv run python franjas.py <tc> <swir>
"""

import sys
import time
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np

import wildfire.core.measures as M
import wildfire.core.measures.vectorize as V
from wildfire.cli import read_input
from wildfire.core.detectors import REGISTRY, DetectionContext, check_requirements
from wildfire.core.timing import Stopwatch
from wildfire.pipeline import AnalysisOptions, _load_scene


def bands(mask, gap=3):
    rows = np.flatnonzero(mask.any(axis=1))
    cuts = np.flatnonzero(np.diff(rows) > gap)
    starts, ends = np.r_[rows[0], rows[cuts + 1]], np.r_[rows[cuts], rows[-1]] + 1
    out = []
    for s, e in zip(starts, ends, strict=True):
        cols = np.flatnonzero(mask[s:e].any(axis=0))
        out.append((slice(max(s - 1, 0), min(e + 1, mask.shape[0])),
                    slice(max(cols[0] - 1, 0), min(cols[-1] + 2, mask.shape[1]))))
    return out


def sub(det, b):
    intensity = det.intensity
    if intensity is not None and intensity.classes is not None:
        intensity = replace(intensity, classes=intensity.classes[b])
    return replace(det, mask=det.mask[b], level=det.level[b],
                   reason_masks={k: v[b] for k, v in det.reason_masks.items()},
                   score=None if det.score is None else det.score[b], intensity=intensity)


def by_bands(det, scene, bl):
    out = []
    for b in bl:
        fake = SimpleNamespace(has_image=scene.has_image[b], georeference=None, scale_m=scene.scale_m)
        out.append(M.measure(sub(det, b), fake))
    return out


def summary_whole(m):
    a = m.measures
    return (a.area.value, tuple(a.area.range), round(a.perimeter.value, 6),
            tuple((x.level, x.area.value, tuple(x.area.range)) for x in a.by_level), a.component_count,
            sorted(c.area.value for c in a.components)[-5:])


def summary_bands(ms):
    area = sum(m.measures.area.value for m in ms)
    lo = sum(m.measures.area.range[0] for m in ms)
    hi = sum(m.measures.area.range[1] for m in ms)
    per = round(sum(m.measures.perimeter.value for m in ms), 6)
    lv = {}
    for m in ms:
        for x in m.measures.by_level:
            v, r = lv.get(x.level, (0, (0, 0)))
            lv[x.level] = (v + x.area.value, (r[0] + x.area.range[0], r[1] + x.area.range[1]))
    order = [x.level for x in ms[0].measures.by_level]
    levels = tuple((k, *lv[k]) for k in ["low", "nominal", "high"] if k in lv)
    count = sum(m.measures.component_count for m in ms)
    comps = sorted(c.area.value for m in ms for c in m.measures.components)[-5:]
    return (area, (lo, hi), per, levels, count, comps)


tc_path, sw_path = sys.argv[1:3]
files = [read_input(Path(p)) for p in (tc_path, sw_path)]
scene = _load_scene(files, None, AnalysisOptions(), Stopwatch())
detections = {}
for det in REGISTRY:
    res = check_requirements(det, scene) or det.detect(scene, DetectionContext(detections=dict(detections)))
    detections[det.kind] = res

for kind, det in detections.items():
    box = V.bounding_box(det.mask, margin=1)
    crop = det.mask[box]
    bl = [(slice(b[0].start + box[0].start, b[0].stop + box[0].start),
           slice(b[1].start + box[1].start, b[1].stop + box[1].start)) for b in bands(crop)]
    px = sum((b[0].stop - b[0].start) * (b[1].stop - b[1].start) for b in bl)
    tw, tb = [], []
    for _ in range(5):
        t = time.perf_counter()
        w = M.measure(det, scene)
        tw.append(time.perf_counter() - t)
        t = time.perf_counter()
        ms = by_bands(det, scene, bl)
        tb.append(time.perf_counter() - t)
    sw_, sb = summary_whole(w), summary_bands(ms)
    same = (sw_[0] == sb[0] and sw_[1] == sb[1] and abs(sw_[2] - sb[2]) < 1e-6
            and [(l, v, r) for l, v, r in sw_[3]] == [(l, v, tuple(r)) for l, v, r in sb[3]] and sw_[4] == sb[4])
    print(f"{kind:12s} recorte {crop.size / 1e6:5.1f} Mpx -> {len(bl):4d} franjas {px / 1e6:5.2f} Mpx | "
          f"measure entero {min(tw):5.3f} s, por franjas {min(tb):5.3f} s | cifras iguales={same}")
    if not same:
        print("   entero:", sw_[:5])
        print("   franjas:", sb[:5])
