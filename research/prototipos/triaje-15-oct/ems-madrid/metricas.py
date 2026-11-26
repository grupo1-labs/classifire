"""Área quemada y fuego activo de un análisis situado en el mapa frente a Copernicus EMS (EMSR900).

Uso (desde backend/):
  PYTHONPATH=. uv run python ../research/prototipos/triaje-15-oct/ems-madrid/metricas.py ANALYSIS_JSON OUT_DIR ETIQUETA IMG1 IMG2 \
      [--products AOI02_DEL_M2,AOI03_DEL_M2] [--transform a,b,c,d,e,f --crs EPSG:xxxx]

Mismo camino que la aceptación del escenario 2 (`tests/acceptance/ems.py::burned_area_in_utm`): la rejilla de
la imagen llevada a la UTM local con la georreferencia del análisis, recortada a la caja del AOI de EMS, y la
verdad de R09 (`r09_ref.ems_ground_truth_on`) en esa malla. Además:
- el fuego activo frente a las líneas (frentes) y los puntos (llamas activas) de EMS (`r09_ref`);
- lo nuestro a más de 100 m de toda área de EMSR900 (`ems.far_from_ems`), en toda la imagen;
- máscaras guardadas en OUT_DIR para la figura.
`--transform/--crs` sustituyen la georreferencia del análisis (para comparar con la caja real de un caso).
"""

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np
import shapely
from pyproj import Transformer
from rasterio.features import rasterize
from rasterio.transform import Affine
from scipy import ndimage as ndi
from shapely.geometry import shape

from tests.acceptance import r09_ref
from tests.acceptance.cases import EMS, EMSR900
from tests.acceptance.ems import _apply, far_from_ems, pixel_grid_in_utm
from wildfire.inputs import InputFile, load

p = argparse.ArgumentParser()
p.add_argument("analysis")
p.add_argument("out")
p.add_argument("label")
p.add_argument("images", nargs=2)
p.add_argument("--products", default="AOI02_DEL_M2,AOI03_DEL_M2")
p.add_argument("--transform")
p.add_argument("--crs")
p.add_argument("--skip-far", action="store_true")
args = p.parse_args()

out = Path(args.out)
out.mkdir(parents=True, exist_ok=True)
products = args.products.split(",")
A = json.loads(Path(args.analysis).read_text())
W, H = A["grid"]["width"], A["grid"]["height"]
geo = A["georeference"]
crs = args.crs or geo["crs"]
T = tuple(float(v) for v in args.transform.split(",")) if args.transform else tuple(geo["transform"])
layers = {L["kind"]: L for L in A["layers"]}
t0 = time.perf_counter()

scene = load([InputFile(Path(f).name, Path(f).read_bytes()) for f in args.images], None)
valid = np.asarray(scene.valid, bool)
assert valid.shape == (H, W), (valid.shape, H, W)
print(f"valid: {valid.mean():.4f} de la imagen; carga {time.perf_counter() - t0:.1f} s")

# Rejilla de la imagen en la UTM local (exacta en el píxel del centro) y recorte a la caja del AOI.
grid, utm = pixel_grid_in_utm(crs, T, W, H)
px_area_m2 = abs(grid.a * grid.e - grid.b * grid.d)
to_utm = Transformer.from_crs("OGC:CRS84", utm, always_xy=True)


def project(geoms):
    move = lambda xy: np.column_stack(to_utm.transform(xy[:, 0], xy[:, 1]))  # noqa: E731
    return [shapely.transform(g, move) for g in geoms]


aoi = shapely.union_all(project([g for pr in products for g in r09_ref.ems_layer(pr, "areaOfInterestA")[0]]))
inv = ~grid
c0, r0, c1, r1 = shapely.transform(aoi, lambda xy: np.column_stack(_apply(inv, xy[:, 0], xy[:, 1]))).bounds
c0, r0 = max(0, math.floor(c0)), max(0, math.floor(r0))
c1, r1 = min(W, math.ceil(c1)), min(H, math.ceil(r1))
shp = (r1 - r0, c1 - c0)
window = grid @ Affine.translation(c0, r0)
print(f"ventana del AOI en la imagen: x {c0}–{c1}, y {r0}–{r1} ({shp[1]}×{shp[0]} px); píxel {math.sqrt(px_area_m2):.2f} m")

# Lo válido, en el centro de cada celda (como burned_area_in_utm).
rows, cols = (i.ravel() + 0.5 for i in np.mgrid[0 : shp[0], 0 : shp[1]])
xs, ys = (np.asarray(w) for w in Transformer.from_crs(utm, crs, always_xy=True).transform(*_apply(window, cols, rows)))
col, row = (np.floor(w).astype(int) for w in _apply(~Affine(*T), xs, ys))
inside = (row >= 0) & (row < H) & (col >= 0) & (col < W)
vc = np.zeros(row.size, bool)
vc[inside] = valid[row[inside], col[inside]]
valid_cells = vc.reshape(shp)
del rows, cols, xs, ys, col, row, inside, vc

truth = r09_ref.ems_ground_truth_on((window, utm, shp), products, valid_cells)
print(f"verdad EMS: dominio {truth['domain'].sum()} celdas, área EMS {truth['a_ref_ha']:.0f} ha; "
      f"frente {truth['front'].sum()} celdas, llamas {len(truth['flames_px'])}; {time.perf_counter() - t0:.1f} s")


def lonlat_geoms(kind, levels=None):
    feats = layers[kind]["contours"]["lonlat"]["features"]
    return [shape(f["geometry"]) for f in feats if levels is None or f["properties"]["level"] in levels]


def pixel_to_utm(geoms):
    """Con --transform: los contornos en píxeles, por la caja dada (crs) hasta la UTM local."""
    tr = Transformer.from_crs(crs, utm, always_xy=True)
    move = lambda xy: np.column_stack(tr.transform(*_apply(Affine(*T), xy[:, 0], xy[:, 1])))  # noqa: E731
    return [shapely.transform(g, move) for g in geoms]


def raster_window(geoms, kind=None, levels=None):
    if args.transform and kind:  # la caja real: los contornos en píxeles, no los lon/lat del registro
        feats = layers[kind]["contours"]["pixel"]["features"]
        geoms = pixel_to_utm([shape(f["geometry"]) for f in feats if levels is None or f["properties"]["level"] in levels])
    else:
        geoms = project(geoms)
    if not geoms:
        return np.zeros(shp, bool)
    return rasterize(geoms, out_shape=shp, transform=window, dtype="uint8").astype(bool)


res = dict(label=args.label, analysis=args.analysis, products=products, crs=crs, transform=T,
           window_px=[c0, r0, c1, r1], px_m=math.sqrt(px_area_m2), a_ref_ha=truth["a_ref_ha"],
           ficha_burned_ha=layers["burned_area"]["measures"]["area"]["value"],
           ficha_burned_unit=layers["burned_area"]["measures"]["area"]["unit"],
           ficha_fire=layers["active_fire"]["measures"]["area"])
burned_levels = {"todo": None, "high": {"high"}}
masks = {}
for name, lv in burned_levels.items():
    pred = raster_window(lonlat_geoms("burned_area", lv), "burned_area", lv)
    m = r09_ref.burned_area_metrics(pred, truth)
    m["precision"] = 1 - m["ce"]
    m["recall"] = 1 - m["oe"]
    res[f"burned_{name}"] = m
    masks[name] = pred
    print(f"área quemada [{name}]: IoU {m['iou']:.4f}  Dice {m['dice']:.4f}  precisión {m['precision']:.4f}  "
          f"recall {m['recall']:.4f}  nuestra {m['a_pred_ha']:.0f} ha  EMS {m['a_ref_ha']:.0f} ha  "
          f"error {m['area_err_pct']:+.2f} %")
    # Sensibilidad al borde: ignora ±2 px del borde de EMS (r09 buffer_px).
    mb = r09_ref.burned_area_metrics(pred, truth, buffer_px=2)
    res[f"burned_{name}_buffer2px"] = mb
    print(f"   sin ±2 px del borde de EMS: IoU {mb['iou']:.4f}")

for name, lv in {"todo": None, "high": {"high"}}.items():
    fire = raster_window(lonlat_geoms("active_fire", lv), "active_fire", lv)
    fr = r09_ref.active_front_metrics(fire, truth)
    hs = r09_ref.hotspot_metrics(fire, truth)
    in_ems_burned = int((fire & truth["burned"]).sum())
    in_dom = int((fire & truth["domain"]).sum())
    res[f"fire_{name}"] = dict(front=fr, hotspots={str(k): v for k, v in hs.items()},
                               px_in_domain=in_dom, px_in_ems_burned=in_ems_burned,
                               ha_in_domain=in_dom * px_area_m2 / 1e4)
    masks[f"fire_{name}"] = fire
    comp = fr.get("completeness", {})
    print(f"fuego activo [{name}]: {in_dom} celdas en el dominio ({in_dom * px_area_m2 / 1e4:.1f} ha), "
          f"{in_ems_burned} dentro del área quemada de EMS; frente: exhaustividad "
          + ", ".join(f"{k} m {v:.2f}" for k, v in comp.items())
          + f"; media EMS→nuestro {fr.get('mean_ref2pred_m', float('nan')):.0f} m; llamas: "
          + ", ".join(f"{r} m {hs[r]['recall']:.2f}" for r in (20, 40, 60, 100) if r in hs)
          + f"; dist {hs.get('dist_m')}")

np.savez_compressed(out / f"{args.label}-ventana.npz", domain=truth["domain"], ems=truth["burned"],
                    front=truth["front"], flames_px=truth["flames_px"], pred=masks["todo"],
                    pred_high=masks["high"], fire=masks["fire_todo"], window_px=np.array([c0, r0, c1, r1]))

# Lo nuestro a más de 100 m de toda área de EMSR900 (cualquier producto y fecha), en toda la imagen.
if not args.skip_far:
    t1 = time.perf_counter()
    far = far_from_ems(grid, utm, (H, W))
    print(f"far_from_ems: {time.perf_counter() - t1:.1f} s")
    aoi_all = shapely.union_all(project([g for pr in EMSR900 for g in r09_ref.ems_layer(pr, "areaOfInterestA")[0]]))
    in_any_aoi = rasterize([aoi_all], out_shape=(H, W), transform=grid, dtype="uint8").astype(bool)
    in_aoi_26 = rasterize([aoi], out_shape=(H, W), transform=grid, dtype="uint8").astype(bool)

    def pixel_mask(kind, levels=None):
        feats = layers[kind]["contours"]["pixel"]["features"]
        g = [shape(f["geometry"]) for f in feats if levels is None or f["properties"]["level"] in levels]
        return rasterize(g, out_shape=(H, W), dtype="uint8").astype(bool) if g else np.zeros((H, W), bool)

    ha = lambda m: float(m.sum()) * px_area_m2 / 1e4  # noqa: E731
    to_ll = Transformer.from_crs(crs, "OGC:CRS84", always_xy=True)
    for kind, lv, tag in (("burned_area", None, "burned_todo"), ("burned_area", {"high"}, "burned_high"),
                          ("active_fire", None, "fire_todo")):
        mk = pixel_mask(kind, lv) & valid
        fm = mk & far
        lab, n = ndi.label(fm, np.ones((3, 3), bool))
        sizes = np.bincount(lab.ravel())[1:]
        order = np.argsort(sizes)[::-1][:12]
        cms = ndi.center_of_mass(fm, lab, order + 1) if n else []
        top = []
        for i, (cy, cx) in zip(order, cms):
            lon, lat = to_ll.transform(*_apply(Affine(*T), np.array([cx + 0.5]), np.array([cy + 0.5])))
            top.append(dict(ha=round(float(sizes[i]) * px_area_m2 / 1e4, 1), centroid_px=[round(cx), round(cy)],
                            lonlat=[round(float(lon[0]), 4), round(float(lat[0]), 4)],
                            in_any_aoi=bool(in_any_aoi[int(cy), int(cx)])))
        res[f"far_{tag}"] = dict(total_ha=ha(mk), far_ha=ha(fm), far_pct=100 * ha(fm) / ha(mk) if mk.any() else None,
                                 far_in_aoi26_ha=ha(fm & in_aoi_26), far_in_any_aoi_ha=ha(fm & in_any_aoi),
                                 far_outside_aois_ha=ha(fm & ~in_any_aoi), n_far_components=int(n), top=top)
        r = res[f"far_{tag}"]
        print(f"lejos de EMSR900 (>100 m) [{tag}]: {r['far_ha']:.0f} de {r['total_ha']:.0f} ha ({r['far_pct']:.1f} %); "
              f"en el AOI del 26 jul {r['far_in_aoi26_ha']:.0f} ha, en algún AOI {r['far_in_any_aoi_ha']:.0f} ha, "
              f"fuera de todo AOI {r['far_outside_aois_ha']:.0f} ha; {n} trozos")
        for t in top[:8]:
            print("    ", t)
        if tag == "burned_todo":
            np.save(out / f"{args.label}-lejos.npy", np.packbits(fm))
    np.save(out / f"{args.label}-far-shape.npy", np.array([H, W]))

(out / f"{args.label}-metricas.json").write_text(json.dumps(res, indent=1, default=float))
print(f"total {time.perf_counter() - t0:.1f} s -> {out / (args.label + '-metricas.json')}")
