"""Calor real en los sitios trampa, con las bandas medidas (bandas.tif de la escena): los píxeles que emiten a
2,2 µm según la prueba de HOTMAP que usa la cadena E3 (B12 ≥ 1,4·B11) con B12 ≥ 0,25, y los del umbral de
semilla de R01 (B12 ≥ 0,35 y B12/B8A ≥ 4). Es la verdad física de "hay algo caliente": una antorcha da fuego
de verdad, aunque no sea un incendio.

Uso (desde backend/): uv run python ../research/prototipos/r22-trampas/calor.py [julio]
Escribe data/external/r22-trampas/calor.json.
"""
import json
import sys
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sitios import SITIOS  # noqa: E402

DATOS = Path(__file__).resolve().parents[3] / "data/external/r22-trampas"

X = f"-{sys.argv[1]}" if len(sys.argv) > 1 else ""  # p. ej. julio: escenas-julio/ y calor-julio.json
res = {}
for sitio in SITIOS:
    ruta = sorted((DATOS / f"escenas{X}" / sitio).glob("*/bandas.tif"))[0]
    with rasterio.open(ruta) as s:
        r = {d: s.read(i).astype("float32") / 10000 for i, d in enumerate(s.descriptions, 1) if d != "SCL"}
        T, crs = s.transform, s.crs
    emite = (r["B12"] >= 1.4 * r["B11"]) & (r["B12"] >= 0.25)
    semilla = (r["B12"] >= 0.35) & (r["B12"] >= 4 * r["B8A"])
    a_ll = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    pts = []
    for f, c in zip(*np.nonzero(emite | semilla)):
        lon, lat = a_ll.transform(*(T * (c + 0.5, f + 0.5)))
        pts.append(dict(lat=round(lat, 5), lon=round(lon, 5), fila=int(f), col=int(c), emite=bool(emite[f, c]),
                        semilla=bool(semilla[f, c]), **{b: round(float(r[b][f, c]), 3) for b in ("B04", "B8A", "B11", "B12")}))
    res[sitio] = dict(escena=str(ruta.parent.name), emite_px=int(emite.sum()), semilla_px=int(semilla.sum()), pixeles=pts[:40])
    print(sitio, ruta.parent.name, "emite", int(emite.sum()), "semilla", int(semilla.sum()), pts[:3])
(DATOS / f"calor{X}.json").write_text(json.dumps(res, indent=1))
