"""Recortes a resolución completa con los contornos. Paneles: crudo | all | none (SWIR o TC).
Leyenda: amarillo = área quemada (posible, contorno), cian = probable (NBR < -0,25), verde claro = lo que añade
el cierre (gap_filled), magenta = fuego activo alto, azul = fuego activo bajo, blanco grueso = humo,
rojo fino = EMS 26 jul (AOI03 M2 + AOI02 M2)."""
import sys, json
import numpy as np, cv2
from PIL import Image, ImageDraw
from common import *

CROPS = {
    # nombre: (x0, y0, w, h, paneles)
    "frente_oeste": (1700, 3850, 1000, 700, ["swir_raw", "swir_all", "swir_none"]),
    "frente_san_juan": (3350, 3300, 1000, 700, ["swir_raw", "swir_all", "tc_all"]),
    "omision_este": (3550, 3750, 1000, 750, ["swir_raw", "swir_all", "tc_raw"]),
    "borde_sur_oeste": (950, 3850, 1300, 750, ["swir_raw", "swir_all", "tc_raw"]),
    "madrid_centro": (8150, 3300, 600, 600, ["swir_raw", "swir_all", "tc_raw"]),
    "fuenlabrada_parla": (7450, 4450, 950, 650, ["swir_raw", "swir_all", "tc_raw"]),
    "aeropuerto": (9050, 2550, 600, 700, ["swir_raw", "swir_all", "tc_raw"]),
    "cicatriz_norte": (3800, 1950, 600, 500, ["swir_raw", "swir_all", "tc_raw"]),
    "embalse_burguillo": (2000, 3250, 1100, 500, ["swir_raw", "swir_all", "swir_none"]),
    "embalse_nw": (1450, 750, 450, 600, ["swir_raw", "swir_all", "swir_none"]),
    "humo_tc": (2600, 4000, 1400, 1000, ["tc_all", "swir_all"]),
    "noroeste_43ha": (2100, 550, 400, 400, ["swir_raw", "swir_all", "tc_raw"]),
    "oeste_fuera_aoi": (650, 4350, 600, 700, ["swir_raw", "swir_all", "tc_raw"]),
    "costura_tc": (5700, 1250, 600, 600, ["tc_raw", "swir_raw"]),
}
names = sys.argv[1:] or list(CROPS)

swir = load(SWIR); tc = load(TC)
MS = {"all": masks("all"), "none": masks("none")}
E = ems()
k3 = np.ones((3, 3), np.uint8)


def outline(mk, th=1):
    er = cv2.erode(mk.astype(np.uint8), k3, iterations=th)
    return mk & ~er.astype(bool)


def paint(img, mk, color, alpha=1.0):
    img[mk] = (img[mk] * (1 - alpha) + np.array(color) * alpha).astype(np.uint8)


def panel(kind, sl):
    base = (swir if kind.startswith("swir") else tc)[sl].copy()
    v = kind.split("_")[1]
    if v == "raw":
        return base
    d = {k: x[sl] for k, x in MS[v].items()}
    paint(base, outline(d["smoke"], 3), (255, 255, 255))
    paint(base, d["ba_gap"], (150, 255, 150), 0.45)
    paint(base, outline(d["ba"], 2), (255, 255, 0))
    paint(base, outline(d["ba_high"], 1), (0, 255, 255))
    paint(base, outline(E["ems_ba"][sl], 1), (255, 0, 0))
    paint(base, outline(cv2.dilate(d["af_low"].astype(np.uint8), k3).astype(bool), 1), (0, 90, 255))
    paint(base, outline(cv2.dilate(d["af_high"].astype(np.uint8), k3).astype(bool), 1), (255, 0, 255))
    return base


for n in names:
    x0, y0, w, h, ps = CROPS[n]
    sl = (slice(y0, y0 + h), slice(x0, x0 + w))
    ims = [panel(p, sl) for p in ps]
    gap = 6
    total_w = len(ims) * w + gap * (len(ims) - 1)
    if total_w <= 2000:
        canvas = np.full((h + 22, total_w, 3), 30, np.uint8)
        for i, im in enumerate(ims):
            canvas[22:, i * (w + gap): i * (w + gap) + w] = im
        pos = [(i * (w + gap) + 4, 4) for i in range(len(ims))]
    else:
        canvas = np.full((len(ims) * (h + 22), w, 3), 30, np.uint8)
        for i, im in enumerate(ims):
            canvas[i * (h + 22) + 22: (i + 1) * (h + 22)] = im
        pos = [(4, i * (h + 22) + 4) for i in range(len(ims))]
    pil = Image.fromarray(canvas)
    dr = ImageDraw.Draw(pil)
    for p, (tx, ty) in zip(ps, pos):
        dr.text((tx, ty), f"{p}  x0={x0} y0={y0} (px de la imagen original)", fill=(255, 255, 255))
    pil.save(f"{OUT}/crop_{n}.png")
    print(n, canvas.shape, flush=True)
