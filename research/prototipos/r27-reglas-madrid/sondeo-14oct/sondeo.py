"""Copia de /tmp/fp-sondeo/sondeo.py (sondeo del 14 oct); R27 solo cambia REPO. Sondeo de solo lectura: reparte lo que marcan los detectores de F1 por su explicación."""

import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]  # R27: la raíz del repo (era .)
sys.path.insert(0, str(REPO / "backend"))
import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.warp import Resampling, reproject
from scipy import ndimage as ndi

from tests.acceptance import r09_ref
import warnings

warnings.filterwarnings("ignore")
from tests.acceptance.cases import EMS, EMSR900
import json, shapely
from shapely.geometry import shape as gshape
from rasterio.features import rasterize
from wildfire.core.detectors import REGISTRY, DetectionContext, check_requirements
from wildfire.inputs import InputFile, load

KNOWN = {  # R05 §2 (falsos-positivos.md, l. 169-182)
    "El Barraco 2026 (otro incendio, activo el 16 jul)": ([(40.4439, -4.6134)], 1200),
    "Las Navas 2025 (cicatriz EFFIS)": (
        [(40.5635, -4.3404), (40.54318, -4.33997), (40.57231, -4.34481)],
        1500,
    ),
    "Navaluenga 2025 (cicatriz EFFIS)": ([(40.4313, -4.7264)], 2500),
    "Navalacruz 2021 (cicatriz como suelo)": ([(40.5026, -4.8346)], 2500),
}
WC = {
    10: "arbolado",
    20: "matorral",
    30: "pasto",
    40: "cultivo",
    50: "urbano",
    60: "suelo desnudo",
    80: "agua",
}


def ems_near(T, crs, shape, layer, metres=100):
    geoms = [
        gshape(f["geometry"])
        for product in EMSR900
        for path in sorted((EMS / product).glob(f"*_{layer}_v1.json"))
        for f in json.loads(path.read_text(encoding="utf-8"))["features"]
        if f.get("geometry")
    ]
    to = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
    geoms = [
        shapely.transform(g, lambda xy: np.column_stack(to.transform(xy[:, 0], xy[:, 1]))) for g in geoms
    ]
    r = rasterize(geoms, shape, transform=T, all_touched=True, dtype="uint8")
    return ndi.distance_transform_edt(r == 0, sampling=(abs(T.e), abs(T.a))) <= metres


def detect(scene):
    dets = {}
    for d in REGISTRY:
        r = check_requirements(d, scene) or d.detect(scene, DetectionContext(detections=dict(dets)))
        dets[d.kind] = r
    return dets


def worldcover(T, crs, shape):
    out = np.zeros(shape, np.uint8)
    with rasterio.open(REPO / "data/external/auxiliares/sierra-oeste-2026/worldcover.tif") as s:
        reproject(rasterio.band(s, 1), out, dst_transform=T, dst_crs=crs, resampling=Resampling.mode)
    return out


def label_components(mask, T, crs, wc, near_ems=None, ems_first=False):
    lab, n = ndi.label(mask, structure=np.ones((3, 3)))
    inv = ~T
    to = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    pts = {k: ([inv * to.transform(lon, lat) for lat, lon in p], r / 20) for k, (p, r) in KNOWN.items()}
    acc = Counter()
    rows, cols = np.nonzero(lab)
    ids = lab[rows, cols]
    order = np.argsort(ids)
    rows, cols, ids = rows[order], cols[order], ids[order]
    bounds = np.searchsorted(ids, np.arange(1, n + 2))
    for i in range(n):
        r, c = rows[bounds[i] : bounds[i + 1]], cols[bounds[i] : bounds[i + 1]]
        why = None
        if ems_first and near_ems is not None:
            for name, m in near_ems.items():
                if m[r, c].mean() >= 0.5:
                    why = name
                    break
        for k, (ps, rad) in pts.items():
            if why is not None:
                break
            if any(np.min(np.hypot(c - x, r - y)) <= rad for x, y in ps):
                why = k
                break
        if why is None and near_ems is not None:
            for name, m in near_ems.items():
                if m[r, c].mean() >= 0.5:
                    why = name
                    break
        if why is None:
            cls = Counter(wc[r, c].tolist()).most_common(1)[0][0]
            why = f"sin explicar: {WC.get(cls, cls)}"
        acc[why] += len(r)
    return acc, n


def show(title, acc, px_ha):
    tot = sum(acc.values())
    print(f"  {title}: {tot * px_ha:.0f} ha")
    for k, v in acc.most_common():
        print(f"    {v * px_ha:8.1f} ha  {v / tot * 100:5.1f} %  {k}")


def hotspots(fire, T, crs, day):
    import csv

    to = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    pts = [
        to.transform(float(r["lon"]), float(r["lat"]))
        for r in csv.DictReader(open(REPO / "data/external/frp-externa/pixeles.csv"))
        if r["hora_utc"].startswith(day)
    ]
    pts = np.array(pts)
    lab, n = ndi.label(fire, structure=np.ones((3, 3)))
    px_ha = abs(T.determinant) / 1e4
    acc = Counter()
    for i, sl in enumerate(ndi.find_objects(lab), 1):
        r, c = np.nonzero(lab[sl] == i)
        x, y = T * (c + sl[1].start + 0.5, r + sl[0].start + 0.5)
        d = np.min(np.hypot(x[:, None] - pts[None, :, 0], y[:, None] - pts[None, :, 1]))
        acc["≤1 km de un foco de SLSTR/FCI" if d <= 1000 else "≤2 km" if d <= 2000 else "a más de 2 km"] += (
            len(r)
        )
    show(
        f"fuego frente a los focos térmicos de otros satélites el {day} ({n} trozos, {len(pts)} focos)",
        acc,
        px_ha,
    )


def case(date, fmt="png-lineal", scale=20.0, products=None, folder=None):
    folder = folder or REPO / "data/external/casos" / date / fmt
    files = [folder / "true_color.png", folder / "swir.png"]
    scene = load([InputFile(p.name, p.read_bytes()) for p in files], scale)
    dets = detect(scene)
    burned, fire, smoke = dets["burned_area"].mask, dets["active_fire"].mask, dets["smoke"].mask
    T, crs, shape = r09_ref.case_grid(folder)
    px_ha = abs(T.determinant) / 1e4
    wc = worldcover(T, crs, shape)
    near_any_ems = {
        "quemado del mismo incendio en otra zona/fecha de EMSR900": ems_near(T, crs, shape, "observedEventA"),
        "zona no analizada por EMS": ems_near(T, crs, shape, "notAnalysedA"),
    }
    future = {
        "(antes del incendio) dentro de lo que EMSR900 verá quemado": near_any_ems[
            "quemado del mismo incendio en otra zona/fecha de EMSR900"
        ]
    }
    print(
        f"== {date} {fmt} @ {scale} m: quemado {burned.sum() * px_ha:.0f} ha, fuego {fire.sum() * px_ha:.1f} ha"
    )
    fire_acc, fn = label_components(
        fire, T, crs, wc, near_any_ems if products else future, ems_first=bool(products)
    )
    show(f"fuego activo ({fn} trozos)", fire_acc, px_ha)
    if date.endswith("07-24"):
        hotspots(fire, T, crs, "2026-07-24")
    if products is None:
        acc, n = label_components(burned, T, crs, wc, future)
        show(f"área quemada ({n} trozos)", acc, px_ha)
        return
    t = r09_ref.ems_ground_truth(folder, products, scene.valid)
    dom, ref = t["domain"], t["burned"]
    edge = ndi.distance_transform_edt(~ref) <= 2  # a ≤40 m del borde de EMS
    tp, fp_in, fn_ = burned & ref, burned & dom & ~ref, ref & ~burned
    print(
        f"  dominio EMS {products}: acierto {tp.sum() * px_ha:.0f} ha;"
        f" de más dentro {fp_in.sum() * px_ha:.0f} ha (borde ≤40 m: {(fp_in & edge).sum() * px_ha:.0f});"
        f" de menos {fn_.sum() * px_ha:.0f} ha (bajo humo: {(fn_ & smoke).sum() * px_ha:.0f})"
    )
    acc, n = label_components(fp_in & ~edge, T, crs, wc, None)
    show(f"de más dentro del dominio, lejos del borde ({n} trozos)", acc, px_ha)
    acc, n = label_components(burned & ~dom, T, crs, wc, near_any_ems, ems_first=True)
    show(f"fuera del dominio de EMS ({n} trozos)", acc, px_ha)


if __name__ == "__main__":
    case("sierra-oeste-2026-07-24", products=["AOI03_DEL_M0"])
    case(
        "2026-07-24",
        "analitica-png (exportación real, sin escala)",
        None,
        ["AOI03_DEL_M0"],
        REPO / "data/cb-exportaciones/2026-07-24/analitica-png",
    )
