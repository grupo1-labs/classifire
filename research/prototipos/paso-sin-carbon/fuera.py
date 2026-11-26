"""Sonda del paso sin carbón: el 1 % de la cadena entera en los casos de Sierra Oeste (no es código de la app).

Uso (desde backend/): PYTHONPATH=. uv run python ../research/prototipos/paso-sin-carbon/fuera.py CARPETA_DE_CASOS [CARPETA_DE_CASOS…]
Por caso (formato) y escala (sin escala y la real), el área quemada de la cadena de main con el paso nuevo y sin él:
- perdido: lo que quita el paso dentro del quemado de EMSR900 de cualquier producto y fecha (observedEventA), sobre lo
  nuestro que caía dentro de ese quemado sin el paso (como «Referencia perdida» de R22);
- lejos: lo que quita a más de 100 m de toda área de EMSR900 (observedEventA o notAnalysedA), `far_from_ems`.
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
import shapely
from pyproj import Transformer
from rasterio.features import rasterize
from shapely.geometry import shape

import wildfire.core.detectors.burned_area as ba
from tests.acceptance import r09_ref
from tests.acceptance.cases import EMS, EMSR900
from tests.acceptance.ems import far_from_ems
from wildfire.core.detectors import ActiveFire, BurnedArea, DetectionContext
from wildfire.inputs import InputFile, load

FORMATOS = {"png-lineal": 20.0, "cb-por-defecto": 20.0, "cb-por-defecto-jpg": 20.0, "cb-por-defecto-60m": 60.0}
_burned = None


def ems_burned_polygons():
    global _burned
    if _burned is None:
        _burned = [shape(f["geometry"]) for product in EMSR900 for path in sorted((EMS / product).glob("*_observedEventA_v1.json"))
                   for f in json.loads(path.read_text())["features"] if f.get("geometry")]
    return _burned


def masks(scene):
    fire = ActiveFire().detect(scene, DetectionContext(main_fire_only=True, detections={}))
    ctx = DetectionContext(main_fire_only=True, detections={"active_fire": fire})
    on = BurnedArea().detect(scene, ctx)
    drop, charred = ba._charred_or_seeded, ba._charred
    ba._charred_or_seeded = lambda closed, *a, **k: closed
    ba._charred = lambda label, bai, sizes: np.ones(sizes.size, np.bool_)
    try:
        off = BurnedArea().detect(scene, ctx)
    finally:
        ba._charred_or_seeded, ba._charred = drop, charred
    return on.mask, off.mask, int(fire.mask.sum())


for root in map(Path, sys.argv[1:]):
    for fmt, real in FORMATOS.items():
        case = root / fmt
        if not case.is_dir():
            continue
        ext = "jpg" if (case / "swir.jpg").exists() else "png"
        files = [case / f"true_color.{ext}", case / f"swir.{ext}"]
        T, crs, shape_ = r09_ref.case_grid(case)
        to = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
        polys = [shapely.transform(g, lambda xy: np.column_stack(to.transform(xy[:, 0], xy[:, 1]))) for g in ems_burned_polygons()]
        ems = rasterize(polys, shape_, transform=T, dtype="uint8").astype(bool)
        far = far_from_ems(T, str(crs), shape_)
        px_ha = abs(T.a * T.e - T.b * T.d) / 1e4
        for scale in (None, real):
            scene = load([InputFile(f.name, f.read_bytes()) for f in files], scale)
            on, off, fire_px = masks(scene)
            removed = off & ~on
            inside = float((off & ems).sum()) * px_ha
            lost = float((removed & ems).sum()) * px_ha
            print(json.dumps(dict(
                caso=f"{root.name}/{fmt}", escala="sin escala" if scale is None else f"{scale:g} m/px",
                fuego_px=fire_px, sin_paso_ha=round(float(off.sum()) * px_ha, 1), con_paso_ha=round(float(on.sum()) * px_ha, 1),
                sin_paso_en_ems_ha=round(inside, 1), perdido_ha=round(lost, 1),
                perdido_pct=round(100 * lost / inside, 3) if inside else None,
                sin_paso_lejos_ha=round(float((off & far).sum()) * px_ha, 1),
                quitado_lejos_ha=round(float((removed & far).sum()) * px_ha, 1),
            ), ensure_ascii=False), flush=True)
