"""Utilidades comunes: carga imágenes de Niebla y rasteriza los contornos del analysis.json."""
import json
import numpy as np
import cv2
from PIL import Image

D = "data/reto/niebla-huelva/"
P = "2026-08-08-00_00_2026-08-08-23_59_Sentinel-2_L2A_"
OUT = "/tmp/triaje-15-oct/calidad-niebla-huelva/"
AJ = "/tmp/triaje-15-oct/analisis/niebla-huelva-none/analysis.json"


def load_imgs():
    tc = np.array(Image.open(D + P + "True_color.jpg").convert("RGB"))
    sw = np.array(Image.open(D + P + "SWIR.jpg").convert("RGB"))
    wf = np.array(Image.open(D + P + "Wildfires.jpg").convert("RGB"))
    return tc, sw, wf


def load_analysis():
    return json.load(open(AJ))


def feature_mask(feat, h, w):
    """Máscara de un Feature MultiPolygon (coordenadas en px x,y). Regla par-impar para los huecos."""
    m = np.zeros((h, w), np.uint8)
    g = feat["geometry"]
    polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
    for poly in polys:
        rings = [np.round(np.array(r)).astype(np.int32) for r in poly]
        sub = np.zeros((h, w), np.uint8)
        cv2.fillPoly(sub, rings, 1)
        m |= sub
    return m


def layer_masks(a, kind):
    h, w = a["grid"]["height"], a["grid"]["width"]
    L = [l for l in a["layers"] if l["kind"] == kind][0]
    out = []
    for f in L["contours"]["pixel"]["features"]:
        out.append((f["properties"]["level"], tuple(f["properties"].get("reasons", [])), feature_mask(f, h, w)))
    return out


def outline(img, mask, color, thick=1):
    cs, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    cv2.drawContours(img, cs, -1, color, thick)
    return img


def save(img, name, maxside=None):
    im = Image.fromarray(img)
    if maxside and max(im.size) > maxside:
        s = maxside / max(im.size)
        im = im.resize((round(im.size[0] * s), round(im.size[1] * s)), Image.LANCZOS)
    im.save(OUT + name)
    return OUT + name
