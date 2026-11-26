"""Rasteriza los contornos de analysis.json (none y all) y las delineaciones EMS del 26 jul.
Guarda las máscaras empaquetadas (np.packbits) en /tmp/triaje-15-oct/calidad-madrid-avila/masks/."""
import json, time, os
import numpy as np
from rasterio.features import rasterize
from rasterio.transform import Affine

OUT = "/tmp/triaje-15-oct/calidad-madrid-avila/masks"
os.makedirs(OUT, exist_ok=True)
W, H = 9930, 6141
EMS = "data/external/ems-emsr900"
t0 = time.time()


def save(name, m):
    np.save(f"{OUT}/{name}.npy", np.packbits(m.astype(bool), axis=None))
    print(f"{name}: {int(m.sum())} px", f"{time.time()-t0:.1f}s", flush=True)


def rast(geoms, transform=Affine.identity()):
    if not geoms:
        return np.zeros((H, W), np.uint8)
    return rasterize(((g, 1) for g in geoms), out_shape=(H, W), transform=transform, fill=0, dtype="uint8")


geo = None
for v in ["none", "all"]:
    a = json.load(open(f"/tmp/triaje-15-oct/analisis/madrid-avila-{v}/analysis.json"))
    if a.get("georeference"):
        geo = a["georeference"]
    for L in a["layers"]:
        k = L["kind"]
        feats = L["contours"]["pixel"]["features"]
        by = {}
        for f in feats:
            p = f["properties"]
            key = p["level"] + ("_gap" if "gap_filled" in p["reasons"] else "") + ("_clip" if "clipped" in p["reasons"] else "")
            by.setdefault(key, []).append(f["geometry"])
        for key, gs in by.items():
            save(f"{v}_{k}_{key}", rast(gs))

# EMS 26 jul: AOI03 DEL M2 (La Atalaya) + AOI02 DEL M2 (Villa del Prado)
tr = Affine(*geo["transform"][:6])
for prod, pref in [("AOI03_DEL_M2", "EMSR900_AOI03_DEL_MONIT02"), ("AOI02_DEL_M2", "EMSR900_AOI02_DEL_MONIT02")]:
    for layer in ["observedEventA", "areaOfInterestA"]:
        fc = json.load(open(f"{EMS}/{prod}/{pref}_{layer}_v1.json"))
        print(prod, layer, len(fc["features"]), fc.get("crs"))
        save(f"ems_{prod}_{layer}", rast([f["geometry"] for f in fc["features"]], tr))
# puntos y líneas de AOI03 M2 a píxeles
inv = ~tr
pts = []
fc = json.load(open(f"{EMS}/AOI03_DEL_M2/EMSR900_AOI03_DEL_MONIT02_observedEventP_v1.json"))
for f in fc["features"]:
    g = f["geometry"]
    cs = [g["coordinates"]] if g["type"] == "Point" else g["coordinates"]
    for c in cs:
        x, y = inv * (c[0], c[1])
        pts.append([x, y])
lines = []
fc = json.load(open(f"{EMS}/AOI03_DEL_M2/EMSR900_AOI03_DEL_MONIT02_observedEventL_v1.json"))
for f in fc["features"]:
    g = f["geometry"]
    ls = [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]
    for l in ls:
        lines.append([list(inv * (c[0], c[1])) for c in l])
json.dump({"points_px": pts, "lines_px": lines}, open(f"{OUT}/ems_aoi03_m2_pl.json", "w"))
print("EMS points", len(pts), "lines", len(lines), f"{time.time()-t0:.1f}s")
