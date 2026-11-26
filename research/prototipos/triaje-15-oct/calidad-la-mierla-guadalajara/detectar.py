# Repite la detección de main sobre La Mierla para tener las máscaras exactas (sin rasterizar polígonos)
# y los pasos intermedios del área quemada. Comprueba que cuadran con analysis.json.
import json
from pathlib import Path

import numpy as np
from wildfire.core.detectors import REGISTRY, DetectionContext, check_requirements
from wildfire.core.detectors import burned_area as ba
from wildfire.core.detectors.base import LEVEL_CODES
from wildfire.inputs.png_pair import InputFile, load_png_pair

D = Path("data/reto/la-mierla-guadalajara")
O = Path("/tmp/triaje-15-oct/calidad-la-mierla-guadalajara")
P = "2026-07-21-00_00_2026-07-21-23_59_Sentinel-2_L2A_"
tc = InputFile(P + "True_color.jpg", (D / (P + "True_color.jpg")).read_bytes())
sw = InputFile(P + "SWIR.jpg", (D / (P + "SWIR.jpg")).read_bytes())
scene = load_png_pair(tc, sw, scale_m=None, swir_composite="B12-B8A-B04")
print("render tc", scene.true_color_render, "swir", scene.swir_render, "filter_scale", scene.filter_scale_m)
print("bands", list(scene.bands), "valid", scene.valid.mean(), "overlay", None if scene.overlay is None else scene.overlay.sum())

dets = {}
for det in REGISTRY:
    ctx = DetectionContext(main_fire_only=True, detections=dict(dets))
    r = check_requirements(det, scene) or det.detect(scene, ctx)
    dets[det.kind] = r
    print(det.kind, "px", int(r.mask.sum()), {k: int((r.level == v).sum()) for k, v in LEVEL_CODES.items()},
          {k: int(v.sum()) for k, v in r.reason_masks.items()}, r.warnings)

# Pasos intermedios del área quemada
b04, b8a, b12 = scene.bands["B04"], scene.bands["B8A"], scene.bands["B12"]
total = b8a + b12
nbr = np.divide(b8a - b12, total, out=np.zeros_like(total), where=total > 0)
raw = scene.valid & (nbr < ba.THRESHOLD)
undefined = raw & (total < ba.UNDEFINED_SUM)  # lo que quita la guarda de agua y sombras
burned0 = scene.valid & (nbr < ba.THRESHOLD) & (total >= ba.UNDEFINED_SUM)
fire = dets["active_fire"].mask
comps = ba._components(burned0, fire, b04, b8a)
nochar = ba._without_char(comps)
keep = ~nochar
far = ba._far_from_main_fire(comps, fire, scene.width, scene.filter_scale_m) & keep
def paint(sel):
    m = np.zeros_like(burned0)
    m.flat[comps.pixels[sel[comps.label]]] = True
    return m
removed_char = paint(nochar)
removed_far = paint(far)
print("raw NBR<-0.1:", int(raw.sum()), "quitado por agua/sombra:", int(undefined.sum()),
      "trozos:", comps.sizes.size, "quitados sin carbón:", int(nochar.sum()), int(removed_char.sum()),
      "lejanos:", int(far.sum()), int(removed_far.sum()))

a = json.load(open("/tmp/triaje-15-oct/analisis/la-mierla-guadalajara-none/analysis.json"))
for L in a["layers"]:
    print("json", L["kind"], L["measures"]["area"]["value"], "== recomputed", int(dets[L["kind"]].mask.sum()))

np.savez_compressed(
    O / "masks.npz",
    fire=fire, fire_level=dets["active_fire"].level,
    fire_clipped=dets["active_fire"].reason_masks["clipped"],
    fire_growth=dets["active_fire"].reason_masks["growth_only"],
    burned=dets["burned_area"].mask, burned_level=dets["burned_area"].level,
    burned_gap=dets["burned_area"].reason_masks["gap_filled"],
    smoke=dets["smoke"].mask, smoke_level=dets["smoke"].level,
    raw=raw, undefined=undefined, removed_char=removed_char, removed_far=removed_far,
    nbr=nbr.astype(np.float32), b04=b04, b8a=b8a, b12=b12, b02=scene.bands["B02"], b03=scene.bands["B03"],
    clipped_b12=scene.clipped.get("B12", np.zeros_like(fire)),
)
print("guardado")
