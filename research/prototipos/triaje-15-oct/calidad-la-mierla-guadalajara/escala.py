# Sensibilidad a la escala declarada: área, trozos y perímetro del área quemada con 60 (supuesta), 20 y 10 m/px.
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
from wildfire.core.detectors import REGISTRY, DetectionContext, check_requirements
from wildfire.core.measures.vectorize import perimeter
from wildfire.inputs.png_pair import InputFile, load_png_pair
D = Path("data/reto/la-mierla-guadalajara")
P = "2026-07-21-00_00_2026-07-21-23_59_Sentinel-2_L2A_"
tc = InputFile(P + "True_color.jpg", (D / (P + "True_color.jpg")).read_bytes())
sw = InputFile(P + "SWIR.jpg", (D / (P + "SWIR.jpg")).read_bytes())
for scale in (None, 20.0, 10.0):
    scene = load_png_pair(tc, sw, scale_m=scale)
    dets = {}
    for det in REGISTRY:
        r = check_requirements(det, scene) or det.detect(scene, DetectionContext(main_fire_only=True, detections=dict(dets)))
        dets[det.kind] = r
    b = dets["burned_area"].mask
    lab, n = ndi.label(b, np.ones((3, 3), bool))
    px = int(b.sum())
    ha = "" if scale is None else f" = {px * scale**2 / 1e4:,.0f} ha"
    print(f"escala {scale}: quemado {px} px{ha}, trozos {n}, perímetro {perimeter(b):.0f} px, fuego {int(dets['active_fire'].mask.sum())} px, humo {int(dets['smoke'].mask.sum())} px, avisos {list(dets['burned_area'].warnings)} {list(dets['smoke'].warnings)}")
