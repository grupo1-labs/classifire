# /// script
# dependencies = ["numpy", "rasterio", "shapely", "pyproj", "scipy"]
# ///
"""Mide el caso denso de focos de la §6 sin incluirlo en la batería rápida.

uv run --script research/prototipos/r9-metricas/medir.py
"""

import json
import os
import resource
import time
from pathlib import Path

import numpy as np
import rasterio

from reference import DATA, ROOT, load_reference


def main():
    os.chdir(ROOT)
    ref = load_reference()
    start = time.perf_counter()
    with rasterio.open(DATA / "sentinel2/sierra-oeste-2026/2026-07-26_S2B/bandas.tif") as src:
        grid, valid = (src.transform, src.crs, src.shape), src.read(7) != 0
    ref.case_grid = lambda *a, **kw: grid
    truth = ref.ems_ground_truth(None, ["AOI02_DEL_M2", "AOI03_DEL_M2"], valid)
    samples = []
    for _ in range(3):
        tick = time.perf_counter()
        metrics = ref.hotspot_metrics(truth["domain"], truth)
        samples.append(time.perf_counter()-tick)
    result = dict(shape=list(grid[2]), fire_px=int(truth["domain"].sum()),
                  n_ref=metrics["n_ref"], n_pred=metrics["n_pred"],
                  hotspot_seconds=samples, median_seconds=float(np.median(samples)),
                  max_rss_process_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,
                  elapsed_seconds=time.perf_counter()-start)
    (Path(__file__).resolve().parent / "tiempos.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
