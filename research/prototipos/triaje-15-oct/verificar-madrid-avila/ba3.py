"""BA-3: anillos y perímetro del área quemada del -all, y la versión limpia (cierre 150 m, sin huecos, partes >= 50 ha)."""
import json
import cv2
import numpy as np
from scipy import ndimage as ndi

S = np.load("/tmp/triaje-15-oct/verificar-madrid-avila/estado.npz")
ba = S["ba_mask"]
lvl = S["ba_level"]
SCALE = 12.346044069818078
HA = SCALE**2 / 1e4
EIGHT = np.ones((3, 3), bool)

a = json.load(open("/tmp/triaje-15-oct/analisis/madrid-avila-all/analysis.json"))
L = next(l for l in a["layers"] if l["kind"] == "burned_area")
feats = L["contours"]["pixel"]["features"]
rings = sum(len(poly) for f in feats for poly in f["geometry"]["coordinates"])
polys = sum(len(f["geometry"]["coordinates"]) for f in feats)
print("JSON: features", len(feats), "poligonos", polys, "anillos (todos los niveles)", rings)
print("JSON perimetro", L["measures"]["perimeter"], "componentes", L["measures"].get("component_count"))
print("JSON by_level", [(b["level"], round(b["area"]["value"])) for b in L["measures"]["by_level"]])


def describe(mask, name):
    n = ndi.label(mask, EIGHT)[1]
    bg, nb = ndi.label(~mask)  # 4-vecindad para el fondo
    border = np.unique(np.concatenate([bg[0], bg[-1], bg[:, 0], bg[:, -1]]))
    holes = nb - len(border[border > 0])
    cs, hier = cv2.findContours(mask.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    length = sum(cv2.arcLength(c, True) for c in cs) * SCALE / 1000
    ext = sum(cv2.arcLength(c, True) for c, h in zip(cs, hier[0]) if h[3] < 0) * SCALE / 1000
    print(f"{name}: {n} trozos, {holes} huecos, {n + holes} anillos, {mask.sum()*HA:.0f} ha, contorno {length:.0f} km (exterior {ext:.0f} km)")


describe(ba, "actual (union)")
hi = lvl == 3
describe(hi, "solo probable (alto)")
r = round(150 / SCALE)
k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
closed = cv2.morphologyEx(ba.astype(np.uint8), cv2.MORPH_CLOSE, k).astype(bool)
filled = ndi.binary_fill_holes(closed)
lab, n = ndi.label(filled, EIGHT)
sizes = np.bincount(lab.ravel())
keep = np.flatnonzero(sizes >= 50 / HA)
keep = keep[keep > 0]
clean = np.isin(lab, keep)
describe(clean, f"limpio (cierre {r} px, sin huecos, >= 50 ha)")
print(f"  área quemada real dentro del limpio: {(ba & clean).sum()*HA:.0f} ha; fuera: {(ba & ~clean).sum()*HA:.0f} ha")
