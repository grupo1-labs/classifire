"""Sonda del paso sin carbón: lo que quita el paso nuevo en un par oficial, frente a EMS (no es código de la app).

Uso (desde backend/): uv run python ../research/prototipos/paso-sin-carbon/medir.py CARPETA_DEL_PAR ANALYSIS_JSON CARPETA_EMS
La georreferencia sale del análisis (situado por el registro). Las máscaras, de los detectores, con el paso y sin él.
- perdido: lo que quita el paso dentro de un área quemada de EMS (observedEventA, cualquier producto y fecha), sobre
  lo nuestro que caía dentro de EMS sin el paso;
- lejos: lo que quita a más de 100 m de toda área de EMS (observedEventA o notAnalysedA), como `far_from_ems`.
"""
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import shapely
from pyproj import Transformer
from rasterio.features import rasterize
from rasterio.transform import Affine
from scipy import ndimage as ndi
from shapely.geometry import shape

import wildfire.core.detectors.burned_area as ba
from wildfire.core.detectors import ActiveFire, BurnedArea, DetectionContext
from tests.acceptance.ems import pixel_grid_in_utm
from wildfire.inputs import InputFile, load

pair_dir, analysis_json, ems_dir = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
# "registro": la escala que midió el registro (el análisis situado en el mapa); si no, sin escala (60 m/px supuestos).
scale_m = json.loads(analysis_json.read_text())["scale_m"] if sys.argv[4:] == ["registro"] else None
files = [sorted(pair_dir.glob(f"*_{n}.jpg"))[0] for n in ("True_color", "SWIR")]
scene = load([InputFile(f.name, f.read_bytes()) for f in files], scale_m)
fire = ActiveFire().detect(scene, DetectionContext(main_fire_only=True, detections={}))
ctx = DetectionContext(main_fire_only=True, detections={"active_fire": fire})
t = time.perf_counter()
on = BurnedArea().detect(scene, ctx)
t_on = time.perf_counter() - t
drop, charred = ba._charred_or_seeded, ba._charred
ba._charred_or_seeded = lambda closed, *a, **k: closed
ba._charred = lambda label, bai, sizes: np.ones(sizes.size, np.bool_)
t = time.perf_counter()
off = BurnedArea().detect(scene, ctx)
t_off = time.perf_counter() - t
ba._charred_or_seeded, ba._charred = drop, charred
removed = off.mask & ~on.mask

geo = json.loads(analysis_json.read_text())["georeference"]
crs, T = geo["crs"], Affine(*geo["transform"])
H, W = on.mask.shape
grid, _ = pixel_grid_in_utm(crs, tuple(geo["transform"]), W, H)  # la malla en la UTM local, para las áreas y los metros
px_m2 = abs(grid.a * grid.e - grid.b * grid.d)
to = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)


def ha(mask):
    return round(float(mask.sum()) * px_m2 / 1e4, 1)


def polygons(layers):
    out = []
    for product in sorted(p for p in ems_dir.iterdir() if p.is_dir()):
        for layer in layers:
            for path in sorted(product.glob(f"*_{layer}_v1.json")):
                for f in json.loads(path.read_text())["features"]:
                    if f.get("geometry"):
                        g = shape(f["geometry"])
                        out.append(shapely.transform(g, lambda xy: np.column_stack(to.transform(xy[:, 0], xy[:, 1]))))
    return out


ems_burned = rasterize(polygons(["observedEventA"]), (H, W), transform=T, dtype="uint8").astype(bool)
areas = rasterize(polygons(["observedEventA", "notAnalysedA"]), (H, W), transform=T, all_touched=True, dtype="uint8")
far = ndi.distance_transform_edt(areas == 0, sampling=(math.hypot(grid.b, grid.e), math.hypot(grid.a, grid.d))) > 100
inside = ha(off.mask & ems_burned)
print(json.dumps(dict(
    par=pair_dir.name, escala_de_los_filtros=scene.filter_scale_m, px_m=round(math.sqrt(px_m2), 2), render=[str(scene.true_color_render), str(scene.swir_render)],
    sin_paso_ha=ha(off.mask), con_paso_ha=ha(on.mask), quitado_ha=ha(removed),
    ems_quemado_ha=ha(ems_burned), sin_paso_en_ems_ha=inside, perdido_en_ems_ha=ha(removed & ems_burned),
    perdido_pct=round(100 * ha(removed & ems_burned) / inside, 3) if inside else None,
    sin_paso_lejos_ha=ha(off.mask & far), con_paso_lejos_ha=ha(on.mask & far), quitado_lejos_ha=ha(removed & far),
    trozos_quitados=int(ndi.label(removed, np.ones((3, 3), bool))[1]),
    aviso_con=on.warnings, aviso_sin=off.warnings, detector_con_s=round(t_on, 2), detector_sin_s=round(t_off, 2),
), ensure_ascii=False, indent=1))
