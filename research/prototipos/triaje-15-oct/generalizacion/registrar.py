"""Prepara una escena de referencia fuera del repo y registra contra ella un par oficial.

Uso: registrar.py <zona_reto> <carpeta_escenas> <escena_relativa> <nombre> [--tambien-otras]
Usa la API del paquete (prepare_library/load_library/register) con entradas propias: no toca library.toml.
"""
import json, sys, time
from pathlib import Path
import numpy as np
from PIL import Image
from rasterio.warp import transform as reproject_points
from wildfire.registration import library as L
from wildfire.registration.search import register

RETO = Path("data/reto")
OUT = Path("/tmp/triaje-15-oct/generalizacion/reference_library")
zona, scenes_dir, escena, nombre = sys.argv[1:5]
entry = L.LibraryEntry(name=nombre, zone="x", date="x", scene=escena)
t = time.perf_counter()
if not (OUT / entry.file_name).exists():
    L.prepare_library([entry], Path(scenes_dir), OUT)
t_prep = time.perf_counter() - t
lib = L.load_library([entry], OUT)
tc = np.asarray(Image.open(next((RETO / zona).glob("*True_color.jpg"))).convert("RGB"))
sw = np.asarray(Image.open(next((RETO / zona).glob("*SWIR.jpg"))).convert("RGB"))
r = register(tc, sw, lib)
res = {"zona": zona, "referencia": nombre, "preparar_s": round(t_prep, 1), "tipo": type(r).__name__,
       "segundos": round(r.seconds, 2), "intentos": [(a.reference_scene, a.image, a.inliers, a.accepted) for a in r.attempts]}
if type(r).__name__ == "Registration":
    a, b, c, d, e, f = r.transform
    h, w = sw.shape[:2]
    px = np.array([[0, 0], [w, 0], [w, h], [0, h], [w / 2, h / 2], [w / 2 + 1, h / 2], [w / 2, h / 2 + 1]], float)
    X = a * px[:, 0] + b * px[:, 1] + c
    Y = d * px[:, 0] + e * px[:, 1] + f
    lon, lat = reproject_points(r.crs, "EPSG:4326", X.tolist(), Y.tolist())
    # escala: el píxel del centro en metros (UTM de la huella)
    from wildfire.registration.method import utm_crs
    m = utm_crs(lon[4], lat[4])
    mx, my = reproject_points("EPSG:4326", m, lon[4:], lat[4:])
    sx = float(np.hypot(mx[1] - mx[0], my[1] - my[0])); sy = float(np.hypot(mx[2] - mx[0], my[2] - my[0]))
    res.update({"crs": r.crs, "transform": r.transform, "inliers": r.inliers, "residuo_m": round(r.residual_m, 1),
                "imagen": r.image, "esquinas_lonlat": [[round(x, 4), round(y, 4)] for x, y in zip(lon[:4], lat[:4])],
                "caja": [round(min(lon[:4]), 4), round(min(lat[:4]), 4), round(max(lon[:4]), 4), round(max(lat[:4]), 4)],
                "escala_m_px": [round(sx, 2), round(sy, 2)], "huella_km": [round(sx * w / 1000, 1), round(sy * h / 1000, 1)]})
print(json.dumps(res, ensure_ascii=False, indent=1))
(Path("/tmp/triaje-15-oct/generalizacion") / f"registro-{zona}-{nombre.replace(' ', '_')}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
