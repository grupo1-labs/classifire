"""Experimentos A/B del resultado básico de Ávila-Madrid, en un solo proceso, sin tocar el repo.

Cada candidata se compara con la función actual: misma salida (comprobada) y el mínimo de N pasadas
alternas, para que la carga de otros agentes afecte a las dos por igual.

Uso: uv run python exp.py <tc> <swir>
"""

import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import KDTree
from skimage.measure._find_contours import _assemble_contours
from skimage.measure._find_contours_cy import _get_contour_segments

import wildfire.core.detectors.burned_area as BA
import wildfire.core.measures as M
import wildfire.core.measures.vectorize as V
import wildfire.inputs.png_pair as PP
from wildfire.cli import read_input
from wildfire.core.detectors import REGISTRY, DetectionContext, check_requirements
from wildfire.core.timing import Stopwatch
from wildfire.pipeline import AnalysisOptions, _load_scene

N = 3


def best(fn, n=N):
    ts = []
    out = None
    for _ in range(n):
        t = time.perf_counter()
        out = fn()
        ts.append(time.perf_counter() - t)
    return min(ts), out


def ab(label, base, cand, same, n=N):
    tb, tc = [], []
    ob = oc = None
    for _ in range(n):
        t = time.perf_counter()
        ob = base()
        tb.append(time.perf_counter() - t)
        t = time.perf_counter()
        oc = cand()
        tc.append(time.perf_counter() - t)
    ok = same(ob, oc)
    print(f"{label:58s} actual {min(tb):6.3f} s  candidata {min(tc):6.3f} s  ahorro {min(tb) - min(tc):+6.3f} s  igual={ok}")
    return min(tb), min(tc), ok


tc_path, sw_path = sys.argv[1:3]
files = [read_input(Path(p)) for p in (tc_path, sw_path)]

# --- 1. Inversión de los renders, en paralelo por franjas de filas (operaciones elemento a elemento) ---
tc, sr = PP.read_png_pair(*files)
pair = PP.prepare_pair(tc, sr)
r_tc, r_sr = pair.renders.true_color.name, pair.renders.swir.name
print(f"renders: TC={r_tc} SWIR={r_sr}; TC {pair.true_color.shape} {pair.true_color.dtype}")


def invert_par(render, channels, n=8):
    h = channels.shape[1]
    bounds = np.linspace(0, h, n + 1).astype(int)
    k = 3 if render == "cb_optimized" else len(channels)
    outs = [np.empty(channels.shape[1:], np.float32) for _ in range(k)]

    def work(i):
        sl = slice(bounds[i], bounds[i + 1])
        for o, r in zip(outs, PP.invert(render, channels[:, sl]), strict=True):
            o[sl] = r

    with ThreadPoolExecutor(n) as ex:
        list(ex.map(work, range(n)))
    return outs


def same_list(a, b):
    return all(np.array_equal(x, y) for x, y in zip(a, b, strict=True))


print("\n== Escena ==")
ab("invert TC (cb_optimized), 8 hilos por franjas", lambda: PP.invert(r_tc, pair.true_color),
   lambda: invert_par(r_tc, pair.true_color), same_list)
ab("invert SWIR (hcv), 8 hilos por franjas", lambda: PP.invert(r_sr, pair.swir[:2]),
   lambda: invert_par(r_sr, pair.swir[:2]), same_list)
ab("invert TC (cb_optimized), 4 hilos por franjas", lambda: PP.invert(r_tc, pair.true_color),
   lambda: invert_par(r_tc, pair.true_color, 4), same_list)
t_prep, _ = best(lambda: PP.prepare_pair(tc, sr), 2)
print(f"prepare_pair (sin cambiar)                                 {t_prep:6.3f} s")
del tc, sr, pair

# --- 2. Escena y detecciones reales, capturando los argumentos de _far_from_main_fire ---
captured = {}
orig_far = BA._far_from_main_fire


def spy(components, fire, width, scale_m):
    captured["args"] = (components, fire, width, scale_m)
    return orig_far(components, fire, width, scale_m)


BA._far_from_main_fire = spy
scene = _load_scene(files, None, AnalysisOptions(), Stopwatch())
detections = {}
det_t = {}
for det in REGISTRY:
    ctx = DetectionContext(detections=dict(detections))
    t = time.perf_counter()
    res = check_requirements(det, scene) or det.detect(scene, ctx)
    det_t[det.kind] = time.perf_counter() - t
    detections[det.kind] = res
BA._far_from_main_fire = orig_far
print("\n== Detectores (una pasada) ==")
for k, v in det_t.items():
    print(f"  {k:12s} {v:6.3f} s")


def far_boundary(components, fire, width, scale_m):
    """Igual que _far_from_main_fire, pero el árbol y las consultas solo con los píxeles del borde (4-vecindad):
    el píxel más cercano de un conjunto a un punto de fuera siempre está en su borde."""
    sizes, label = components.sizes, components.label
    biggest = int(np.argmax(sizes))
    anchors = BA._with_char(components, label == biggest) & (sizes >= BA.ANCHOR_MIN_HA * 1e4 / scale_m**2)
    anchors[biggest] = True
    near = anchors | components.on_fire
    candidates = ~near[label]
    if candidates.any():
        h = fire.shape[0]
        anchor = np.concatenate((components.pixels[anchors[label]], np.flatnonzero(fire)))
        anchor_b = _border(anchor, h, width)
        cand_idx = np.flatnonzero(candidates)
        cand_pix = components.pixels[cand_idx]
        cb = _border_mask(cand_pix, h, width)
        radius = BA.MAIN_FIRE_RADIUS_M / scale_m
        tree = KDTree(np.column_stack(np.divmod(anchor_b, width)))
        points = np.column_stack(np.divmod(cand_pix[cb], width))
        distance = tree.query(points, distance_upper_bound=radius + 1)[0]
        near[label[cand_idx[cb]][distance <= radius]] = True
    return ~near


def _border_mask(idx, h, w):
    img = np.zeros((h + 2) * (w + 2), bool)  # con marco de 1 px, que cuenta como dentro (no es borde)
    r, c = np.divmod(idx, w)
    p = (r + 1) * (w + 2) + (c + 1)
    img[p] = True
    # el marco cuenta como del conjunto: un píxel del borde de la imagen no es borde por eso
    img.reshape(h + 2, w + 2)[[0, -1], :] = True
    img.reshape(h + 2, w + 2)[:, [0, -1]] = True
    W = w + 2
    inner = img[p - 1] & img[p + 1] & img[p - W] & img[p + W]
    return ~inner


def _border(idx, h, w):
    idx = np.unique(idx)
    return idx[_border_mask(idx, h, w)]


comps, fire, width, scale_m = captured["args"]
print(f"\n== _far_from_main_fire: {comps.pixels.size} px en trozos, {comps.sizes.size} trozos ==")
ab("_far_from_main_fire con el borde (árbol y consultas)", lambda: orig_far(comps, fire, width, scale_m),
   lambda: far_boundary(comps, fire, width, scale_m), lambda a, b: np.array_equal(a, b))
# Con la escala real (12,35 m/px del registro): el radio pasa de 83 a 405 px
ab("  ídem con 12,35 m/px (la del registro)", lambda: orig_far(comps, fire, width, 12.35),
   lambda: far_boundary(comps, fire, width, 12.35), lambda a, b: np.array_equal(a, b), n=2)

# --- 3. Medidas: por capa y por pieza ---
print("\n== measure() por capa (mínimo de 3) ==")
layer_t = {}
for kind, det in detections.items():
    t, _ = best(lambda d=det: M.measure(d, scene))
    layer_t[kind] = t
    print(f"  {kind:12s} {t:6.3f} s  px={int(np.count_nonzero(det.mask))}")
print(f"  suma         {sum(layer_t.values()):6.3f} s")

seq_t, _ = best(lambda: [M.measure(d, scene) for d in detections.values()], 2)
with ThreadPoolExecutor(3) as ex:
    par_t, _ = best(lambda: list(ex.map(lambda d: M.measure(d, scene), detections.values())), 2)
print(f"  3 capas en 3 hilos: {par_t:6.3f} s frente a {seq_t:6.3f} s en serie")

print("\n== find_contours por zona: segmentos (Cython) frente a ensamblado (Python) ==")
for kind, det in detections.items():
    box = V.bounding_box(det.mask, margin=1)
    mask, codes = det.mask[box], det.level[box]
    for level, code in M.LEVEL_CODES.items():
        lm = codes == code
        if not lm.any():
            continue
        zb = V.bounding_box(lm)
        padded = np.pad(lm[zb], 1).astype(np.float32)
        t0 = time.perf_counter()
        f64 = padded.astype(np.float64)
        t1 = time.perf_counter()
        seg = _get_contour_segments(f64, 0.5, True, mask=None)
        t2 = time.perf_counter()
        rings = _assemble_contours(seg)
        t3 = time.perf_counter()
        print(f"  {kind:12s} {level:8s} recorte {str(padded.shape):14s} float64 {t1 - t0:5.3f}  segmentos {t2 - t1:5.3f} ({len(seg)})  ensamblado {t3 - t2:5.3f} ({len(rings)} anillos)")
        del f64, seg, rings

print("\n== Fuego activo disperso: piezas sobre el recorte entero frente a franjas sin filas vacías ==")
fa = detections["active_fire"].mask
box = V.bounding_box(fa, margin=1)
crop = fa[box]
has_image = scene.has_image[box]


def bands(mask, gap=3):
    """Franjas de filas con algo, separadas por >= gap filas vacías, cada una con su caja de columnas y 1 px de
    margen: lo que está en franjas distintas no se toca ni en 3x3."""
    rows = np.flatnonzero(mask.any(axis=1))
    cuts = np.flatnonzero(np.diff(rows) > gap)
    starts = np.r_[rows[0], rows[cuts + 1]]
    ends = np.r_[rows[cuts], rows[-1]] + 1
    out = []
    for s, e in zip(starts, ends, strict=True):
        cols = np.flatnonzero(mask[s:e].any(axis=0))
        out.append((slice(max(s - 1, 0), min(e + 1, mask.shape[0])),
                    slice(max(cols[0] - 1, 0), min(cols[-1] + 2, mask.shape[1]))))
    return out


bl = bands(crop)
area_b = sum((b[0].stop - b[0].start) * (b[1].stop - b[1].start) for b in bl)
print(f"  recorte {crop.shape} = {crop.size / 1e6:.1f} Mpx; {len(bl)} franjas = {area_b / 1e6:.2f} Mpx")


def whole():
    return (M.area_range(crop, has_image), V.perimeter(crop), len(V.find_rings(crop)),
            ndi.label(crop, np.ones((3, 3), bool))[1])


def by_bands():
    lo = hi = 0
    per = 0.0
    nr = 0
    nl = 0
    for b in bl:
        m = crop[b]
        a = M.area_range(m, has_image[b])
        lo, hi = lo + a[0], hi + a[1]
        per += V.perimeter(m)
        nr += len(V.find_rings(m))
        nl += ndi.label(m, np.ones((3, 3), bool))[1]
    return ((lo, hi), per, nr, nl)


ab("area_range+perimeter+find_rings+label, franjas", whole, by_bands,
   lambda a, b: a[0] == b[0] and abs(a[1] - b[1]) < 1e-6 and a[2] == b[2] and a[3] == b[3])

print("\n== Trabajo repetido dentro de measure() ==")
for kind, det in detections.items():
    box = V.bounding_box(det.mask, margin=1)
    mask, hi = det.mask[box], scene.has_image[box]
    t, _ = best(lambda: M.area_range(mask, hi))
    t2, _ = best(lambda: ndi.label(mask, np.ones((3, 3), bool)))
    print(f"  {kind:12s} recorte {str(mask.shape):14s} area_range {t:5.3f} s (se repite en el nivel más bajo)  label {t2:5.3f} s")
