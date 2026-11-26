"""Verificación independiente de NH-1 y NH-2 (Niebla). Solo lee el repo; escribe en /tmp/triaje-15-oct/verificar-niebla-huelva/."""
import json

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from skimage.draw import polygon as skpoly

from wildfire.core.measures.vectorize import perimeter as bk_perimeter
from wildfire.inputs.dispatch import load
from wildfire.inputs.png_pair import InputFile

D = "data/reto/niebla-huelva/"
P = "2026-08-08-00_00_2026-08-08-23_59_Sentinel-2_L2A_"
OUT = "/tmp/triaje-15-oct/verificar-niebla-huelva/"
AJ = "/tmp/triaje-15-oct/analisis/niebla-huelva-none/analysis.json"

tc = np.array(Image.open(D + P + "True_color.jpg").convert("RGB"))
sw = np.array(Image.open(D + P + "SWIR.jpg").convert("RGB"))
wf = np.array(Image.open(D + P + "Wildfires.jpg").convert("RGB"))
a = json.load(open(AJ))
H, W = a["grid"]["height"], a["grid"]["width"]


def fmask(feat):
    m = np.zeros((H, W), bool)
    for poly in feat["geometry"]["coordinates"]:
        e = np.zeros((H, W), bool)
        ext = np.array(poly[0], float)
        rr, cc = skpoly(ext[:, 1] - 0.5, ext[:, 0] - 0.5, (H, W))
        e[rr, cc] = True
        for hole in poly[1:]:
            ho = np.array(hole, float)
            rr, cc = skpoly(ho[:, 1] - 0.5, ho[:, 0] - 0.5, (H, W))
            e[rr, cc] = False
        m |= e
    return m


L = {l["kind"]: l for l in a["layers"]}
ba_feats = L["burned_area"]["contours"]["pixel"]["features"]
high = np.zeros((H, W), bool)
nom = np.zeros((H, W), bool)
gap = np.zeros((H, W), bool)
for f in ba_feats:
    m = fmask(f)
    lv, rs = f["properties"]["level"], f["properties"]["reasons"]
    if lv == "high":
        high |= m
    elif "gap_filled" in rs:
        gap |= m
    else:
        nom |= m
smoke = np.zeros((H, W), bool)
for f in L["smoke"]["contours"]["pixel"]["features"]:
    smoke |= fmask(f)
fire = np.zeros((H, W), bool)
for f in L["active_fire"]["contours"]["pixel"]["features"]:
    fire |= fmask(f)
ba = high | nom | gap
print("== rasterizado: high", int(high.sum()), "(JSON 22086)  total", int(ba.sum()), "(JSON 160107)  solapes",
      int((high & nom).sum() + (high & gap).sum() + (nom & gap).sum()))

# ---------- NH-1: trozos, anillos, perímetros ----------
print("== NH-1")
print("perímetro backend sobre la máscara rasterizada:", round(bk_perimeter(ba), 1), "(JSON 22321.5)")
n8 = ndi.label(ba, np.ones((3, 3)))[1]
n4 = ndi.label(ba)[1]
print("trozos 8-conexos", n8, " 4-conexos", n4, " (JSON component_count", L["burned_area"]["measures"]["component_count"], ")")
cs, hier = cv2.findContours(ba.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
nh = int((hier[0][:, 3] >= 0).sum())
print("anillos de la unión (RETR_CCOMP):", len(cs), " de ellos huecos:", nh)
# Lo que dibuja el visor: un grupo por nivel (nominal = nominal + gap_filled, sin fronteras compartidas; high aparte)
lv_nom = nom | gap
r_nom = len(cv2.findContours(lv_nom.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)[0])
r_high = len(cv2.findContours(high.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)[0])
print("líneas cerradas que pinta el visor: nivel posible", r_nom, "+ nivel probable", r_high, "=", r_nom + r_high)
print("longitud de línea que pinta el visor (backend perimeter por nivel):",
      round(bk_perimeter(lv_nom) + bk_perimeter(high)), "px")

lab8, _ = ndi.label(ba, np.ones((3, 3)))
sz = np.bincount(lab8.ravel()); sz[0] = 0
main = lab8 == np.argmax(sz)
print("trozo mayor:", int(main.sum()), "px2; perímetro con huecos", round(bk_perimeter(main)),
      "; sin huecos", round(bk_perimeter(ndi.binary_fill_holes(main))))
print("toda la capa sin huecos (solo exteriores):", round(bk_perimeter(ndi.binary_fill_holes(ba))))
# Lo que se llevan los trozos lejos del incendio principal (bbox del incendio principal ampliada)
box = np.zeros((H, W), bool); box[388 - 30:1117 + 30, 830 - 30:1575 + 30] = True
print("perímetro de la capa dentro de la caja del incendio principal:", round(bk_perimeter(ba & box)),
      "; fuera:", round(bk_perimeter(ba & ~box)))
for r in (4, 8, 12):
    se = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    env = ndi.binary_fill_holes(cv2.morphologyEx(ba.astype(np.uint8), cv2.MORPH_CLOSE, se).astype(bool))
    l, _ = ndi.label(env); s = np.bincount(l.ravel()); s[0] = 0
    m = l == np.argmax(s)
    print(f"cierre r={r} + huecos rellenos, trozo mayor: {int(m.sum())} px2, perímetro exterior (backend) {bk_perimeter(m):.0f} px")

# ---------- simulación del visor (solo área quemada) ----------
def hatch(shape, period=6, width=2):
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    return ((xx + yy) % period) < width


def viewer(base, x0, y0, x1, y1, s):
    crop = base[y0:y1, x0:x1]
    cw, ch = round((x1 - x0) * s), round((y1 - y0) * s)
    img = cv2.resize(crop, (cw, ch), interpolation=cv2.INTER_AREA).astype(np.float32)
    col = np.array((200, 30, 110), np.float32)
    al = 150 / 255
    hn = cv2.resize(lv_nom[y0:y1, x0:x1].astype(np.uint8), (cw, ch), interpolation=cv2.INTER_NEAREST).astype(bool)
    hh = cv2.resize(high[y0:y1, x0:x1].astype(np.uint8), (cw, ch), interpolation=cv2.INTER_NEAREST).astype(bool)
    m = hn & hatch((ch, cw))
    img[m] = img[m] * (1 - al) + col * al
    img[hh] = img[hh] * (1 - al) + col * al
    img = img.astype(np.uint8)
    for mk in (lv_nom, high):
        cs, _ = cv2.findContours(mk[y0:y1, x0:x1].astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
        cs = [np.round((c.astype(np.float32) + 0.5) * s - 0.5).astype(np.int32) for c in cs]
        cv2.polylines(img, cs, True, (200, 30, 110), 1, cv2.LINE_AA)
    return img


Image.fromarray(viewer(sw, 0, 0, W, H, 1400 / W)).save(OUT + "nh1_visor_simulado_entero_1400px.png")
Image.fromarray(viewer(sw, 800, 370, 1600, 1140, 1.0)).save(OUT + "nh1_visor_simulado_incendio_1a1.png")
pan = np.hstack([sw[370:1140, 800:1600], np.zeros((770, 4, 3), np.uint8), viewer(sw, 800, 370, 1600, 1140, 1.0)])
Image.fromarray(pan).save(OUT + "nh1_swir_vs_visor_1a1.png")

# ---------- NH-2: NBR ----------
print("== NH-2")
files = [InputFile(P + "True_color.jpg", open(D + P + "True_color.jpg", "rb").read()),
         InputFile(P + "SWIR.jpg", open(D + P + "SWIR.jpg", "rb").read())]
scene = load(files)
b04, b8a, b12 = (scene.bands[b] for b in ("B04", "B8A", "B12"))
tot = b8a + b12
nbr = np.divide(b8a - b12, tot, out=np.zeros_like(tot), where=tot > 0)
np.save(OUT + "nbr.npy", nbr.astype(np.float32))
env = np.load("/tmp/triaje-15-oct/calidad-niebla-huelva/envolvente_visual.npy")
print(f"envolvente (la del otro agente): {int(env.sum())} px2; detectado dentro {int((ba & env).sum())} "
      f"({(ba & env).sum() / env.sum():.1%}); detectado fuera {int((ba & ~env).sum())}")
om = env & ~ba
bins = [(-9, -0.1), (-0.1, -0.05), (-0.05, 0), (0, 0.03), (0.03, 0.1), (0.1, 9)]


def hist(mask):
    v = nbr[mask]
    return "  ".join(f"[{lo:+.2f},{hi:+.2f}) {((v >= lo) & (v < hi)).mean():5.1%}" for lo, hi in bins)


print("omisión dentro de la envolvente:", int(om.sum()), "px2; bajo humo", int((om & smoke).sum()))
print("  NBR de la omisión:", hist(om))
print("  NBR de lo detectado:", hist(ba & env))
sectors = {
    "lóbulo SO (850-1080,800-1050)": (850, 800, 1080, 1050),
    "sector E (1380-1480,500-780)": (1380, 500, 1480, 780),
    "vegetación sana O (500-700,700-900)": (500, 700, 700, 900),
    "campiña SE (1900-2400,1200-1500)": (1900, 1200, 2400, 1500),
    "campiña SO (0-800,1200-1546)": (0, 1200, 800, 1546),
    "parcelas O (1006-1056,560-610)": (1006, 560, 1056, 610),
    "mina (1340-1420,1080-1140)": (1340, 1080, 1420, 1140),
}
for n, (x0, y0, x1, y1) in sectors.items():
    v = nbr[y0:y1, x0:x1]
    sm = np.zeros((H, W), bool); sm[y0:y1, x0:x1] = True
    print(f"{n:38s} NBR p10 {np.percentile(v, 10):+.3f} p50 {np.percentile(v, 50):+.3f} p90 {np.percentile(v, 90):+.3f} | "
          f"detectado {ba[y0:y1, x0:x1].mean():5.1%} | dentro env {env[y0:y1, x0:x1].mean():5.1%} | "
          f"det/env {(ba & env & sm).sum() / max(1, (env & sm).sum()):5.1%} | NBR en [-0.1,0) {((v >= -0.1) & (v < 0)).mean():5.1%}")
    print("     ", hist(sm))
# Lejos del incendio: cuánto suelo con NBR en [-0.1, 0) hay sin incendio
far = ~ndi.binary_dilation(env, iterations=150) & (tot >= 0.1)
v = nbr[far]
print(f"lejos (>150 px de la envolvente): {far.sum()} px; NBR en [-0.1,0): {((v >= -0.1) & (v < 0)).mean():.1%}; "
      f"< -0.1: {(v < -0.1).mean():.1%}; NBR p10 {np.percentile(v, 10):+.3f} p50 {np.percentile(v, 50):+.3f}")
band = (nbr >= -0.1) & (nbr < 0) & (tot >= 0.1)
print(f"píxeles con NBR en [-0.1,0) en toda la imagen: {int(band.sum())}; dentro de la envolvente {int((band & env).sum())} "
      f"({(band & env).sum() / band.sum():.1%})")
np.savez_compressed(OUT + "masks.npz", high=high, nom=nom, gap=gap, smoke=smoke, fire=fire)
