"""Perímetro: el que sale (todos los trozos y huecos) frente a uno limpio (cierre 150 m, huecos rellenos,
trozos >= 50 ha), y lo mismo para EMS. Más cifras del fuego activo en lo urbano. Vista reducida del limpio."""
import json, csv
import numpy as np, cv2
from PIL import Image
from scipy import ndimage as ndi
from common import *

SC = 12.346
E = ems()
d = masks("all")
dn = masks("none")


def perim_m(mk):
    cs, _ = cv2.findContours(mk.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    return sum(cv2.arcLength(c, True) for c in cs) * SC, len(cs)


def clean(mk, close_px=12, min_ha=50):
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * close_px + 1, 2 * close_px + 1))
    c = cv2.morphologyEx(mk.astype(np.uint8), cv2.MORPH_CLOSE, k).astype(bool)
    c = ndi.binary_fill_holes(c)
    n, lab, st, _ = cv2.connectedComponentsWithStats(c.astype(np.uint8), connectivity=8)
    keep = np.zeros(n, bool)
    keep[1:] = st[1:, cv2.CC_STAT_AREA] * SC * SC / 1e4 >= min_ha
    return keep[lab], int(keep.sum())


res = {}
for name, mk in [("all", d["ba"]), ("none", dn["ba"]), ("ems", E["ems_ba"])]:
    p, nc = perim_m(mk)
    cm, ncomp = clean(mk)
    pc, ncc = perim_m(cm)
    res[name] = dict(area_ha=round(mk.sum() * SC * SC / 1e4), perim_km=round(p / 1000), rings=nc,
                     clean_area_ha=round(cm.sum() * SC * SC / 1e4), clean_perim_km=round(pc / 1000), clean_rings=ncc, clean_parts=ncomp)
    if name == "all":
        clean_all = cm
    if name == "ems":
        clean_ems = cm
# IoU de los limpios dentro de la AOI
aoi = E["ems_aoi"]
tp = (clean_all & clean_ems).sum(); fp = (clean_all & ~clean_ems & aoi).sum(); fn = (clean_ems & ~clean_all).sum()
res["clean_iou_in_aoi"] = round(float(tp / (tp + fp + fn)), 3)
res["clean_all_outside_aoi_ha"] = round(float((clean_all & ~aoi).sum() * SC * SC / 1e4))

# fuego activo en lo urbano (x > 5500: la mitad este, lejos del incendio) y según su motivo
af_parts = {k: m(f"all_active_fire_{k}") for k in ["high", "low", "low_clip"]}
east = np.zeros((H, W), bool); east[:, 5500:] = True
for k, mk in af_parts.items():
    n, lab, st, _ = cv2.connectedComponentsWithStats((mk & east).astype(np.uint8), connectivity=8)
    res[f"af_{k}_east_x5500_comps"] = int(n - 1); res[f"af_{k}_east_x5500_px"] = int((mk & east).sum())
n, lab, st, _ = cv2.connectedComponentsWithStats((d["af"] & east).astype(np.uint8), connectivity=8)
res["af_east_x5500_comps_union"] = int(n - 1)
# trozos de área quemada (all) con fuego activo encima en la mitad este
n, lab, st, _ = cv2.connectedComponentsWithStats((d["ba"] & east).astype(np.uint8), connectivity=8)
on = np.unique(lab[d["af"] & east & d["ba"]]); on = on[on > 0]
res["ba_east_comps"] = int(n - 1); res["ba_east_ha"] = round(float((d["ba"] & east).sum() * SC * SC / 1e4))
res["ba_east_comps_with_af"] = int(len(on)); res["ba_east_ha_in_comps_with_af"] = round(float(st[on, cv2.CC_STAT_AREA].sum() * SC * SC / 1e4))
print(json.dumps(res, indent=1))
json.dump(res, open(f"{OUT}/stats_perimetro.json", "w"), indent=1)

# vista reducida (x5) de la zona del incendio: contorno actual (amarillo) frente al limpio (rojo) y EMS limpio (blanco)
F = 4
x0, y0, x1, y1 = 600, 2600, 5800, 5200
sw = load(SWIR)[y0:y1, x0:x1]
w, h = (x1 - x0) // F, (y1 - y0) // F
im = cv2.resize(sw, (w, h), interpolation=cv2.INTER_AREA)


def red(mk):
    return cv2.resize(mk[y0:y1, x0:x1].astype(np.float32), (w, h), interpolation=cv2.INTER_AREA) >= 0.5


def ol(mk, t=1):
    return mk & ~cv2.erode(mk.astype(np.uint8), np.ones((3, 3), np.uint8), iterations=t).astype(bool)


im[ol(red(d["ba"]))] = (255, 255, 0)
im[ol(red(clean_ems), 1)] = (255, 255, 255)
im[ol(red(clean_all), 2)] = (255, 0, 0)
Image.fromarray(im).save(f"{OUT}/perimetro_actual_vs_limpio.png")
print("png", im.shape)
