"""Reproduce el -all de madrid-avila (escala 12,346 m/px) con los detectores de main y guarda el estado
interno del área quemada: trozos antes del cierre, si tienen fuego activo encima, si anclan y por qué
se quedan. Salida: /tmp/triaje-15-oct/verificar-madrid-avila/estado_" + (os.environ.get("ESCALA") or "all") + ".npz"""
import time
import numpy as np
from pathlib import Path
from scipy import ndimage as ndi
from scipy.spatial import KDTree

from wildfire.inputs.dispatch import load
from wildfire.inputs.png_pair import InputFile
from wildfire.core.detectors import ActiveFire, BurnedArea, DetectionContext
from wildfire.core.detectors import burned_area as ba
from wildfire.core.detectors.base import LEVEL_CODES

REPO = Path(".")
D = REPO / "data/reto/madrid-avila"
tc = D / "2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_True_color.jpg"
sw = D / "2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_SWIR.jpg"
import os; SCALE = None if os.environ.get("ESCALA") == "none" else 12.346044069818078
t0 = time.time()
scene = load([InputFile(tc.name, tc.read_bytes()), InputFile(sw.name, sw.read_bytes())], SCALE)
print("escena", f"{time.time()-t0:.1f}s", scene.filter_scale_m, scene.overlay is not None and scene.overlay.any())
af = ActiveFire().detect(scene, DetectionContext())
ctx = DetectionContext(main_fire_only=True, detections={"active_fire": af})
bd = BurnedArea().detect(scene, ctx)
print("AF px", int(af.mask.sum()), "BA px", int(bd.mask.sum()), "warnings", bd.warnings)

# Estado interno, como en BurnedArea.detect
domain, (b04, b8a, b12) = ba._fill_overlay(scene)
total = b8a + b12
nbr = np.divide(b8a - b12, total, out=np.zeros_like(total), where=total > 0)
burned = domain & (nbr < ba.THRESHOLD) & (total >= ba.UNDEFINED_SUM)
fire = af.mask
comps = ba._components(burned, fire, b04, b8a)
without_char = ba._without_char(comps)
keep = ~without_char
sizes, label = comps.sizes, comps.label
scale = scene.filter_scale_m
biggest = int(np.argmax(sizes))
withchar_big = ba._with_char(comps, label == biggest)
anchors = withchar_big & (sizes >= ba.ANCHOR_MIN_HA * 1e4 / scale**2)
anchors[biggest] = True
on_fire = comps.on_fire.copy()
# fuego activo por nivel en cada trozo
lvl = af.level
fire_high = fire & (lvl == LEVEL_CODES["high"])
lab_img = np.zeros(burned.shape, np.int32)
lab_img.flat[comps.pixels] = label + 1
n = sizes.size
on_fire_high = np.zeros(n, bool)
on_fire_high[lab_img[fire_high & burned] - 1] = True
# distancia de cada trozo candidato al ancla (trozos ancla + todo el fuego) y al ancla solo-alto
radius = ba.MAIN_FIRE_RADIUS_M / scale
near_direct = anchors | on_fire
cand = ~near_direct[label]
anchor_px = np.concatenate((comps.pixels[anchors[label]], np.flatnonzero(fire)))
tree = KDTree(np.column_stack(np.divmod(anchor_px, scene.width)))
pts = np.column_stack(np.divmod(comps.pixels[cand], scene.width))
dist = tree.query(pts, distance_upper_bound=radius + 1)[0]
near_by_dist = np.zeros(n, bool)
near_by_dist[label[cand][dist <= radius]] = True
far = ~(near_direct | near_by_dist) & keep
final_keep = keep & ~far
print("trozos", n, "keep", int(final_keep.sum()), "far", int(far.sum()), "far px", int(sizes[far].sum()))
np.savez_compressed(
    "/tmp/triaje-15-oct/verificar-madrid-avila/estado_" + (os.environ.get("ESCALA") or "all") + ".npz",
    lab_img=lab_img, sizes=sizes, on_fire=on_fire, on_fire_high=on_fire_high, anchors=anchors,
    withchar_big=withchar_big, near_by_dist=near_by_dist, without_char=without_char, final_keep=final_keep,
    ba_mask=bd.mask, ba_level=bd.level, af_mask=af.mask, af_level=af.level, biggest=biggest,
    burned=burned, nbr=nbr.astype(np.float16),
)
print("hecho", f"{time.time()-t0:.1f}s")
