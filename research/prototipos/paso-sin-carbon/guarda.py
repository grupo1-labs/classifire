"""Sonda del paso sin carbón: la regla de R22 con la guarda de R26 (solo quita trozos todo «posible», sin fuego a 1 px y
a más de 500 m de todo trozo con «probable»), frente a la regla entera y a la cadena sin el paso, en un par oficial.

Uso (desde backend/): PYTHONPATH=. uv run python ../research/prototipos/paso-sin-carbon/guarda.py CARPETA_DEL_PAR ANALYSIS_JSON CARPETA_EMS [registro]
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
import shapely
from pyproj import Transformer
from rasterio.features import rasterize
from rasterio.transform import Affine
from scipy import ndimage as ndi
from shapely.geometry import shape

import wildfire.core.detectors.burned_area as ba
from tests.acceptance.ems import pixel_grid_in_utm
from wildfire.core.detectors import ActiveFire, BurnedArea, DetectionContext
from wildfire.core.detectors.nbr import PROBABLE
from wildfire.inputs import InputFile, load

pair_dir, analysis_json, ems_dir = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
A = json.loads(analysis_json.read_text())
scale_m = A["scale_m"] if sys.argv[4:] == ["registro"] else None
files = [sorted(pair_dir.glob(f"*_{n}.jpg"))[0] for n in ("True_color", "SWIR")]
scene = load([InputFile(f.name, f.read_bytes()) for f in files], scale_m)
fire = ActiveFire().detect(scene, DetectionContext(main_fire_only=True, detections={}))
ctx = DetectionContext(main_fire_only=True, detections={"active_fire": fire})
drop, charred = ba._charred_or_seeded, ba._charred
on = BurnedArea().detect(scene, ctx)


def guarded(closed, bands, fire_mask, scale):
    full = drop(closed, bands, fire_mask, scale)
    gone = closed & ~full
    if not gone.any():
        return full
    b04, b8a, b12 = bands
    total = b8a + b12
    nbr = np.divide(b8a - b12, total, out=np.zeros_like(total), where=total > 0)
    labels, count = ndi.label(closed, np.ones((3, 3), bool))
    probable = np.zeros(count + 1, bool)
    probable[np.unique(labels[closed & (nbr < PROBABLE)])] = True
    probable[0] = False
    near_fire = np.zeros(count + 1, bool)
    near_fire[np.unique(labels[ndi.binary_dilation(fire_mask, np.ones((3, 3), bool)) & closed])] = True
    # Distancia a todo trozo con probable, en metros con la escala de los filtros.
    dist = ndi.distance_transform_edt(~probable[labels]) * scale
    near_prob = np.zeros(count + 1, bool)
    near_prob[np.unique(labels[closed & (dist <= 500)])] = True
    protect = probable | near_fire | near_prob  # la guarda: estos no se quitan
    protect[0] = False
    return full | (gone & protect[labels])


ba._charred_or_seeded = guarded
mid = BurnedArea().detect(scene, ctx)
ba._charred_or_seeded = lambda closed, *a, **k: closed
ba._charred = lambda label, bai, sizes: np.ones(sizes.size, np.bool_)
off = BurnedArea().detect(scene, ctx)
ba._charred_or_seeded, ba._charred = drop, charred

geo = A["georeference"]
crs, T = geo["crs"], Affine(*geo["transform"])
H, W = on.mask.shape
grid, _ = pixel_grid_in_utm(crs, tuple(geo["transform"]), W, H)
px_m2 = abs(grid.a * grid.e - grid.b * grid.d)
to = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
ha = lambda m: round(float(m.sum()) * px_m2 / 1e4, 1)  # noqa: E731


def polygons(layers):
    out = []
    for product in sorted(p for p in ems_dir.iterdir() if p.is_dir()):
        for layer in layers:
            for path in sorted(product.glob(f"*_{layer}_v1.json")):
                for f in json.loads(path.read_text())["features"]:
                    if f.get("geometry"):
                        out.append(shapely.transform(shape(f["geometry"]), lambda xy: np.column_stack(to.transform(xy[:, 0], xy[:, 1]))))
    return out


ems = rasterize(polygons(["observedEventA"]), (H, W), transform=T, dtype="uint8").astype(bool)
areas = rasterize(polygons(["observedEventA", "notAnalysedA"]), (H, W), transform=T, all_touched=True, dtype="uint8")
far = ndi.distance_transform_edt(areas == 0, sampling=(math.hypot(grid.b, grid.e), math.hypot(grid.a, grid.d))) > 100
inside = ha(off.mask & ems)
# Lo que pierde la regla entera, por distancia (m reales) a lo que se queda.
lost = (off.mask & ~on.mask) & ems
d_keep = ndi.distance_transform_edt(~on.mask) * math.sqrt(px_m2)
by_dist = {f"<= {d} m": ha(lost & (d_keep <= d)) for d in (50, 100, 250, 500, 1000)}
out = {"par": pair_dir.name, "escala": scene.filter_scale_m, "en_ems_sin_paso_ha": inside, "lejos_sin_paso_ha": ha(off.mask & far),
       "perdido_entera_por_distancia_a_lo_que_queda": by_dist}
for name, det in (("entera", on), ("con_guarda_r26", mid)):
    removed = off.mask & ~det.mask
    out[name] = dict(quitado_ha=ha(removed), perdido_ha=ha(removed & ems), perdido_pct=round(100 * ha(removed & ems) / inside, 3),
                     quitado_lejos_ha=ha(removed & far))
print(json.dumps(out, ensure_ascii=False))
