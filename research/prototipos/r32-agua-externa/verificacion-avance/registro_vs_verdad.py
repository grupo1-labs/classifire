"""R32, verificación: el error de la georreferencia del registro frente a la verdadera, en casos de la Sierra Oeste
(dentro de la biblioteca), y lo que cambia la zona de las dos reglas. Desde backend/:
  uv run python ../research/prototipos/r32-agua-externa/verificacion-avance/registro_vs_verdad.py
Registra las dos imágenes de 8 bits del caso contra la escena de la biblioteca (Sierra Oeste 16 jul, S2A), como
examen.cmd_registrar, y mide la distancia en el terreno entre la posición registrada y la verdadera (bandas.tif) en
una malla de 7 × 7 puntos de la imagen.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from pyproj import Geod, Transformer
from rasterio.transform import Affine

AQUI = Path(__file__).resolve().parent
R32 = AQUI.parent
REPO = R32.parents[2]
sys.path[:0] = [str(AQUI), str(R32 / "examen")]
import verificar as V  # noqa: E402
import examen as E  # noqa: E402
from wildfire.registration import Registration, prepare_reference, register  # noqa: E402

REF = REPO / "data/external/sentinel2/sierra-oeste-2026/2026-07-16_S2A"
CASOS = [REPO / "data/external/casos/sierra-oeste-2026-07-24" / f for f in ("cb-por-defecto-jpg", "png-lineal")] + \
        [REPO / "data/external/casos/sierra-oeste-2026-07-26" / f for f in ("cb-por-defecto-jpg",)]
FU = REPO / "data/external/r32-agua/fuentes/sierra-oeste-2026"
imgs, crs_ref, T_ref = E.leer_render(REF)
ref = prepare_reference(REF.name, imgs["true_color"], imgs["swir"], crs_ref, T_ref)
geod = Geod(ellps="WGS84")
out = []
for carpeta in CASOS:
    if not (carpeta / "caso.json").exists():
        continue
    ext = "jpg" if (carpeta / "swir.jpg").exists() else "png"
    tc, sw = (np.asarray(Image.open(carpeta / f"{n}.{ext}").convert("RGB")) for n in ("true_color", "swir"))
    r = register(tc, sw, [ref], "B12-B8A-B04")
    T_true, crs_true, forma = V.comun.r09_ref.case_grid(carpeta)
    fila = dict(caso=str(carpeta.relative_to(REPO)), forma=list(forma), aceptado=isinstance(r, Registration))
    if isinstance(r, Registration):
        h, w = forma
        cc, ff = np.meshgrid(np.linspace(0, w, 7), np.linspace(0, h, 7))
        xt, yt = Affine(*tuple(T_true)[:6]) * (cc.ravel(), ff.ravel())
        lon_t, lat_t = Transformer.from_crs(crs_true, "EPSG:4326", always_xy=True).transform(xt, yt)
        xr, yr = Affine(*tuple(r.transform)[:6]) * (cc.ravel(), ff.ravel())
        lon_r, lat_r = Transformer.from_crs(r.crs, "EPSG:4326", always_xy=True).transform(xr, yr)
        _, _, d = geod.inv(lon_t, lat_t, lon_r, lat_r)
        # la zona de cada regla con la georreferencia del registro frente a la verdadera (píxeles distintos)
        Tr = Affine(*tuple(r.transform)[:6])
        zg_t, zg_r = V.zona_gsw(FU / "gsw_max_extent.tif", T_true, crs_true, forma)[0], V.zona_gsw(FU / "gsw_max_extent.tif", Tr, r.crs, forma)[0]
        zo_t, zo_r = V.zona_osm(FU / "osm.geojson", T_true, crs_true, forma), V.zona_osm(FU / "osm.geojson", Tr, r.crs, forma)
        fila |= dict(residuo_m=round(r.residual_m, 2), inliers=r.inliers, crs_registro=r.crs,
                     error_m=dict(mediana=round(float(np.median(d)), 1), p90=round(float(np.percentile(d, 90)), 1),
                                  max=round(float(d.max()), 1), centro=round(float(d[24]), 1)),
                     gsw_px=[int(zg_t.sum()), int(zg_r.sum())], gsw_distintos_pct=round(float((zg_t != zg_r).sum() / max(zg_t.sum(), 1) * 100), 1),
                     osm_px=[int(zo_t.sum()), int(zo_r.sum())], osm_distintos_pct=round(float((zo_t != zo_r).sum() / max(zo_t.sum(), 1) * 100), 1))
    else:
        fila["motivo"] = getattr(r, "reason", None)
    print(json.dumps(fila), flush=True)
    out.append(fila)
(AQUI / "resultados").mkdir(exist_ok=True)
(AQUI / "resultados" / "registro-vs-verdad.json").write_text(json.dumps(out, indent=1))
