# /// script
# dependencies = ["numpy", "rasterio", "shapely", "pyproj", "scipy"]
# ///
"""Reproduce la §5, el control de rasterización y los tiempos de la §6, sin red.

uv run --script research/prototipos/r9-metricas/reproducir.py
Procesa una escena cada vez. Solo escribe JSON en este prototipo.
"""

import argparse
import hashlib
import json
import os
import platform
import resource
import time
from pathlib import Path

import numpy as np
import rasterio
import shapely
from pyproj import Transformer
from rasterio.features import rasterize
from rasterio.transform import Affine
from scipy import ndimage as ndi

from reference import DATA, ROOT, load_reference, source

HERE = Path(__file__).resolve().parent


def nbr(r8, r12):
    return np.divide(r8-r12, r8+r12, out=np.zeros_like(r8), where=(r8+r12) > 0)


def detect(r8, r12, valid):
    # La §5 no limita el crecimiento ni descarta componentes pequeños.
    ratio = np.divide(r12, r8, out=np.full_like(r8, np.inf), where=r8 > 0)
    seeds = (r12 >= 0.35) & (ratio >= 4) & valid
    candidates = (r12 >= 0.25) & (ratio >= 2) & valid
    labels, _ = ndi.label(candidates, np.ones((3, 3), bool))
    fire = np.isin(labels, np.unique(labels[seeds])) & candidates
    return nbr(r8, r12) < -0.1, fire


def read_case(directory):
    if (directory / "bandas.tif").exists():
        with rasterio.open(directory / "bandas.tif") as src:
            r8, r12 = src.read((5, 7)).astype(np.float64) / 10000
        valid = r12 != 0
    else:
        with rasterio.open(next(directory.glob("swir.*"))) as src:
            r12, r8 = src.read((1, 2)).astype(np.float64) / (255 * 2.5)
        valid = (r8 > 0) | (r12 > 0)
    return r8, r12, valid


def evaluate(ref, directory, products, repetitions=1):
    r8, r12, valid = read_case(directory)
    burned, fire = detect(r8, r12, valid)
    times = {k: [] for k in ("ems_ground_truth", "burned_area_metrics", "active_front_metrics", "hotspot_metrics")}
    for _ in range(repetitions):
        start = time.perf_counter()
        truth = ref.ems_ground_truth(directory, products, valid)
        times["ems_ground_truth"].append(time.perf_counter()-start)
        values = {}
        for name, mask in (("burned_area_metrics", burned), ("active_front_metrics", fire), ("hotspot_metrics", fire)):
            start = time.perf_counter()
            values[name] = getattr(ref, name)(mask, truth)
            times[name].append(time.perf_counter()-start)
    result = dict(shape=list(valid.shape), domain_px=int(truth["domain"].sum()),
                  front_px=int(truth["front"].sum()), fire_px=int(fire.sum()),
                  fire_domain_px=int((fire & truth["domain"]).sum()),
                  px_m=truth["px_m"], px_size_m=list(truth.get("px_size_m", (truth["px_m"],)*2)),
                  area=values["burned_area_metrics"], front=values["active_front_metrics"],
                  hotspots=values["hotspot_metrics"], times_s=times)
    return result, truth, (r8, r12, valid)


def ceiling(ref, truth, directory):
    """Compara el control de 20 m con el vector rasterizado a 5 m en el mismo dominio."""
    transform, crs, _ = ref.case_grid(directory)
    rows, cols = np.nonzero(truth["domain"])
    r0, r1, c0, c1 = rows.min(), rows.max()+1, cols.min(), cols.max()+1
    fwd = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
    geometries, _ = ref.ems_layer("AOI03_DEL_M0", "observedEventA")
    geometries = shapely.transform(np.array(geometries, object), lambda xy: np.column_stack(fwd.transform(xy[:, 0], xy[:, 1])))
    fine = rasterize(geometries, ((r1-r0)*4, (c1-c0)*4),
                     transform=transform * Affine.translation(c0, r0) * Affine.scale(0.25), dtype="uint8").astype(bool)
    expand = lambda a: a[r0:r1, c0:c1].repeat(4, 0).repeat(4, 1)
    domain, perfect = expand(truth["domain"]), expand(truth["burned"])
    def iou(pred):
        return int((pred & fine & domain).sum()) / int(((pred | fine) & domain).sum())
    shifts = {}
    for distance in (-20, -10, 0, 10, 20):
        shift = distance // 5
        shifted = ndi.shift(perfect, (0, shift), order=0, mode="constant", cval=0, prefilter=False)
        shifted_vector = ndi.shift(fine, (0, shift), order=0, mode="constant", cval=0, prefilter=False)
        shifts[str(distance)] = dict(aggregate20_vs_vector5=iou(shifted), vector5_vs_vector5=iou(shifted_vector))
    return dict(shifts_x_m=shifts, control=ref.burned_area_metrics(truth["burned"], truth),
                vector_unclipped_ha=float(shapely.union_all(geometries).area / 10000), fine_step_m=5)


def clean(value):
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeticiones", type=int, default=3)
    args = parser.parse_args()
    os.chdir(ROOT)  # Los caso.json existentes guardan escena relativa a la raíz.
    ref = load_reference()
    start = time.perf_counter()
    result = dict(reference_sha256=hashlib.sha256(source().encode()).hexdigest(), cases={})
    root = DATA / "casos/sierra-oeste-2026-07-24"
    for name in ("bandas", "png-lineal", "jpg", "recorte-reescalado"):
        row, truth, (r8, r12, valid) = evaluate(ref, root/name, ["AOI03_DEL_M0"], args.repeticiones)
        result["cases"][name] = row
        if name == "bandas":
            result["ceiling"] = ceiling(ref, truth, root/name)
            prior = DATA / "sentinel2/sierra-oeste-2026/2026-07-16_S2A/bandas.tif"
            with rasterio.open(prior) as src:
                a8, a12 = src.read((5, 7)).astype(np.float64) / 10000
            # Misma malla, sin corregir el registro entre fechas: reproduce la línea base de R09.
            both_valid = valid & (a12 != 0)
            dnbr_truth = ref.ems_ground_truth(root/name, ["AOI03_DEL_M0"], both_valid)
            result["dnbr"] = ref.burned_area_metrics(nbr(a8, a12)-nbr(r8, r12) > 0.27, dnbr_truth)
            del a8, a12, dnbr_truth
        print(f"{name}: IoU={row['area']['iou']:.6f}; frentes={row['front']['completeness']}; llamas={row['hotspots'][40]['recall']:.6f}", flush=True)
        del truth, r8, r12, valid
    directory = DATA / "sentinel2/sierra-oeste-2026/2026-07-26_S2B"
    original = ref.case_grid
    with rasterio.open(directory / "bandas.tif") as src:
        grid = (src.transform, src.crs, src.shape)
    ref.case_grid = lambda *a, **kw: grid
    row, truth, (r8, r12, valid) = evaluate(ref, directory, ["AOI02_DEL_M2", "AOI03_DEL_M2"], args.repeticiones)
    row["area_nbr_minus005"] = ref.burned_area_metrics(nbr(r8, r12) < -0.05, truth)
    result["cases"]["2026-07-26_S2B"] = row
    ref.case_grid = original
    del truth, r8, r12, valid
    directory = DATA / "casos/sierra-oeste-2026-07-26/bandas"
    row, truth, arrays = evaluate(ref, directory, ["AOI02_DEL_M2", "AOI03_DEL_M2"], 1)
    result["cases"]["2026-07-26_S2A"] = row
    result["environment"] = dict(platform=platform.platform(), cpu_count=os.cpu_count(),
                                  elapsed_s=time.perf_counter()-start, max_rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,
                                  repetitions=args.repeticiones)
    (HERE/"resultados.json").write_text(json.dumps(clean(result), ensure_ascii=False, indent=2, allow_nan=False)+"\n")
    print(json.dumps(result["environment"], ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
