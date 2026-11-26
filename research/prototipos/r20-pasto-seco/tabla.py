"""R20: la tabla por trozo del área quemada, en todas las fechas y formatos.

Corre el análisis como el jueves (la carga y los detectores del registro, con la cercanía activada),
parte el área quemada en trozos, calcula sus rasgos (`rasgos.py`) y cuenta en cada trozo los píxeles de
cada etiqueta:

- `q`: quemado de referencia. En muestra (24 y 26 jul), EMS de la misma adquisición. Fuera de muestra en la
  Sierra Oeste (29 jul, 2 y 8 ago), la unión de EMSR900 de todas las fechas (regla del centro), como R05.
  En Tres Cantos, EFFIS 2025. El 16 jul (control, antes del gran incendio) no hay.
- `fp`: error nuestro lejos de todo. En muestra, dentro del dominio de EMS a más de 40 m de su quemado (1,5 px a 60 m), o
  fuera del dominio a más de 100 m de todo EMSR900. Fuera de muestra, a más de 100 m de todo EMSR900 (o de
  EFFIS 2025 en Tres Cantos). El 16 jul, todo lo que no es ajeno.
- `ajeno`: quemado real de otro incendio, conocido: cicatrices de EFFIS 2018–2025 y El Barraco 2026
  (que no está en EFFIS). Es falso positivo para el encargo, pero no «error del detector».
- `gris`: lo demás (el borde de EMS, la franja de 100 m, el humo de otra fecha…). No cuenta.

WorldCover se apunta solo para entender (`wc`), nunca es un rasgo.

Uso, desde backend/ (usa su entorno):
    uv run python ../research/prototipos/r20-pasto-seco/tabla.py so-0724 so-0726 ...
Escribe data/external/r20-tabla/<escena>.csv.
"""

import csv
import functools
import json
import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "backend"))
sys.path.insert(0, str(HERE))

import numpy as np
import rasterio
import shapely
from pyproj import Transformer
from rasgos import rasgos
from rasterio.features import rasterize
from rasterio.warp import Resampling, reproject
from scipy import ndimage as ndi
from shapely.geometry import shape as gshape
from tests.acceptance import r09_ref
from tests.acceptance.cases import EMS, EMSR900
from tests.acceptance.ems import far_from_ems
from wildfire.core.detectors import REGISTRY, DetectionContext, check_requirements
from wildfire.inputs import InputFile, load

CASOS = REPO / "data/external/r20-casos"
OUT = REPO / "data/external/r20-tabla"
EFFIS = REPO / "data/external/r20-effis"
AUX = REPO / "data/external/auxiliares"

# escena → (zona, grupo, productos de EMS de la misma adquisición)
ESCENAS = {
    "so-0716": ("sierra-oeste-2026", "control", None),
    "so-0724": ("sierra-oeste-2026", "muestra", ("AOI03_DEL_M0",)),
    "so-0726": ("sierra-oeste-2026", "muestra", ("AOI02_DEL_M2", "AOI03_DEL_M2")),
    "so-0729": ("sierra-oeste-2026", "fuera", None),
    "so-0802": ("sierra-oeste-2026", "fuera", None),
    "so-0808": ("sierra-oeste-2026", "fuera", None),
    "tc-0813": ("tres-cantos-2025", "fuera", None),
}
# formato → escala dada a la CLI
FORMATOS = {"png-lineal": 20.0, "cb-por-defecto": 20.0, "jpg": 20.0, "cb-por-defecto-jpg": 20.0,
            "cb-por-defecto-60m": 60.0, "cb-por-defecto-60m-jpg": 60.0}
BARRACO = (40.4439, -4.6134, 1200)  # R05 §2: activo el 16 jul, no está en EFFIS
EDGE_M = 40
FAR_M = 100


def detect(scene):
    dets = {}
    for d in REGISTRY:
        dets[d.kind] = check_requirements(d, scene) or d.detect(scene, DetectionContext(detections=dict(dets)))
    return dets


@functools.cache
def _ems_burned_geoms():
    return [gshape(f["geometry"]) for p in EMSR900 for path in sorted((EMS / p).glob("*_observedEventA_v1.json"))
            for f in json.loads(path.read_text(encoding="utf-8"))["features"] if f.get("geometry")]


def ems_union(T, crs, shape):
    """Quemado de cualquier producto y fecha de EMSR900, regla del centro (comun.quemado_ems de R05)."""
    to = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
    gs = shapely.transform(np.array(_ems_burned_geoms(), dtype=object),
                           lambda xy: np.column_stack(to.transform(xy[:, 0], xy[:, 1])))
    return rasterize(list(gs), shape, transform=T, dtype="uint8").astype(bool)


def effis_years(zona, T, crs, shape):
    """Año del último quemado de EFFIS 2018–2025 por píxel (0 = ninguno), como cicatriz.effis de R05."""
    year = np.zeros(shape, np.uint16)
    for f in sorted((EFFIS / zona).glob("effis_*.tif")):
        a = np.zeros(shape, np.uint8)
        with rasterio.open(f) as s:
            reproject(s.read(1), a, src_transform=s.transform, src_crs=s.crs, dst_transform=T, dst_crs=crs,
                      resampling=Resampling.max)
        year[a > 0] = int(f.stem[-4:])
    return year


def worldcover(zona, T, crs, shape):
    out = np.zeros(shape, np.uint8)
    with rasterio.open(AUX / zona / "worldcover.tif") as s:
        reproject(rasterio.band(s, 1), out, dst_transform=T, dst_crs=crs, resampling=Resampling.mode)
    return out


def disk(lat, lon, radius_m, T, crs, shape):
    x, y = ~T * Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform(lon, lat)
    yy, xx = np.ogrid[: shape[0], : shape[1]]
    return np.hypot(xx - x, yy - y) * abs(T.a) <= radius_m


def etiquetas(escena, folder, scene, T, crs, shape):
    zona, grupo, productos = ESCENAS[escena]
    m = abs(T.a)
    valid = scene.valid
    year = effis_years(zona, T, crs, shape)
    if zona == "tres-cantos-2025":
        q = (year == 2025) & valid
        far = ndi.distance_transform_edt(year != 2025) * m > FAR_M
        ajeno = (year > 0) & (year != 2025)
    else:
        ajeno = (year > 0) | disk(*BARRACO, T, crs, shape)
        far = far_from_ems(T, crs, shape)
        if grupo == "control":
            q = np.zeros(shape, bool)
            far = np.ones(shape, bool)
        elif grupo == "muestra":
            t = r09_ref.ems_ground_truth(folder, productos, valid)
            q = t["burned"]
            # El borde: 40 m, como el sondeo; a 60 m, 1,5 px (el borde de R05), que 40 m no llega a un píxel.
            lejos_borde = ndi.distance_transform_edt(~q) * m > max(EDGE_M, 1.5 * m)
            far = (t["domain"] & lejos_borde) | (far & ~t["domain"])
        else:
            q = ems_union(T, crs, shape) & valid
    ajeno &= ~q & valid
    fp = far & valid & ~q & ~ajeno
    return q, fp, ajeno


def caso(escena, formato):
    folder = CASOS / escena / formato
    ext = "jpg" if formato.endswith("jpg") else "png"
    files = [folder / f"true_color.{ext}", folder / f"swir.{ext}"]
    scale = FORMATOS[formato]
    t0 = time.perf_counter()
    scene = load([InputFile(p.name, p.read_bytes()) for p in files], scale)
    dets = detect(scene)
    t_an = time.perf_counter() - t0
    ba = dets["burned_area"]
    fire = dets["active_fire"].mask
    smoke = dets["smoke"].mask if hasattr(dets["smoke"], "mask") else np.zeros_like(fire)
    T, crs, shape = r09_ref.case_grid(folder)
    assert shape == ba.mask.shape, (shape, ba.mask.shape)
    t1 = time.perf_counter()
    lab, n, f = rasgos(ba.mask, ba.level, fire, scene.bands, scene.valid, scale,
                       gap=ba.reason_masks.get("gap_filled"))
    t_rasgos = time.perf_counter() - t1
    q, fp, ajeno = etiquetas(escena, folder, scene, T, crs, shape)
    zona = ESCENAS[escena][0]
    wc = worldcover(zona, T, crs, shape)
    count = lambda m: np.bincount(lab[m & (lab > 0)], minlength=n + 1)[1:]
    cols = {"q_px": count(q), "fp_px": count(fp), "ajeno_px": count(ajeno), "smoke_px": count(smoke)}
    # Clase de WorldCover mayoritaria del trozo (solo para entender)
    wc_major = np.zeros(n, int)
    if n:
        best = np.zeros(n)
        for c in (10, 20, 30, 40, 50, 60, 80, 90, 95, 100):
            k = count(wc == c)
            better = k > best
            wc_major[better], best[better] = c, k[better]
    rows = []
    for i in range(n):
        r = {"escena": escena, "formato": formato, "grupo": ESCENAS[escena][1], "escala_m": scale, "trozo": i + 1,
             "wc": int(wc_major[i])}
        r.update({k: int(v[i]) for k, v in cols.items()})
        r.update({k: float(v[i]) for k, v in f.items()})
        rows.append(r)
    # Total del caso: el quemado de referencia que ve el análisis (para el % de pérdida)
    resumen = {"escena": escena, "formato": formato, "trozos": n, "quemado_px": int(ba.mask.sum()),
               "q_detectado_px": int((q & ba.mask).sum()), "q_px": int(q.sum()), "fp_px": int((fp & ba.mask).sum()),
               "ajeno_px": int((ajeno & ba.mask).sum()), "px_ha": scale**2 / 1e4,
               "segundos_analisis": round(t_an, 2), "segundos_rasgos": round(t_rasgos, 2)}
    print(json.dumps(resumen), flush=True)
    return rows, resumen


def main(escenas):
    OUT.mkdir(parents=True, exist_ok=True)
    for escena in escenas:
        rows, res = [], []
        for formato in FORMATOS:
            r, s = caso(escena, formato)
            rows += r
            res.append(s)
        with open(OUT / f"{escena}.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        (OUT / f"{escena}.resumen.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:] or list(ESCENAS))
