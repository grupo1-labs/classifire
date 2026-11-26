# Verificación independiente de LM-01: rasteriza el área quemada desde analysis.json (no desde masks.npz del
# otro agente), comprueba la medida del perímetro y la compara con contornos exteriores de varias formas.
# Uso: verif.py <analysis.json> <alto> <ancho> <salida.npz>
import json
import sys

import numpy as np
from scipy import ndimage as ndi
from skimage.draw import polygon as skpoly

from wildfire.core.measures.vectorize import perimeter

path, H, W, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
a = json.load(open(path))
L = next(l for l in a["layers"] if l["kind"] == "burned_area")
E8 = np.ones((3, 3), bool)


def raster(features):
    m = np.zeros((H, W), bool)
    for f in features:
        fm = np.zeros((H, W), bool)
        for poly in f["geometry"]["coordinates"]:
            for ring in poly:
                r = np.asarray(ring)
                rr, cc = skpoly(r[:, 1] - 0.5, r[:, 0] - 0.5, (H, W))
                fm[rr, cc] ^= True
        m |= fm
    return m


feats = L["contours"]["pixel"]["features"]
burned = raster(feats)
high = raster([f for f in feats if f["properties"]["level"] == "high"])
nominal = raster([f for f in feats if f["properties"]["level"] == "nominal"])
low = raster([f for f in feats if f["properties"]["level"] == "low"])
meas = L["measures"]
print(f"JSON: área {meas['area']['value']:.0f} px, perímetro {meas['perimeter']['value']:.1f} px, trozos {meas['component_count']}")
print(f"raster desde JSON: área {burned.sum()} px, perimeter() {perimeter(burned):.1f} px")
lab, n = ndi.label(burned, E8)
s = np.bincount(lab.ravel()); s[0] = 0
print(f"trozos (8-vec): {n}; >=100 px: {(s >= 100).sum()}; px en trozos <100: {s[(s > 0) & (s < 100)].sum()}; mayor: {s.max()} px ({s.max() / burned.sum():.1%})")
# huecos del área quemada (unión): fondo 4-conexo encerrado
filled_all = ndi.binary_fill_holes(burned)
holes = filled_all & ~burned
hl, hn = ndi.label(holes)  # 4-vecindad para el fondo
hs = np.bincount(hl.ravel()); hs[0] = 0
print(f"huecos en la unión: {hn}; px {holes.sum()}; huecos de 1 px: {(hs == 1).sum()}; <=10 px: {((hs > 0) & (hs <= 10)).sum()}; mayor hueco {hs.max()} px")
p_total = perimeter(burned)
p_noholes = perimeter(filled_all)
print(f"perímetro sin huecos (todos los trozos rellenos): {p_noholes:.0f} px -> los huecos aportan {p_total - p_noholes:.0f} px ({(p_total - p_noholes) / p_total:.0%})")
main = lab == s.argmax()
p_main = perimeter(main); p_main_f = perimeter(ndi.binary_fill_holes(main))
print(f"trozo mayor: {p_main:.0f} px; sin huecos: {p_main_f:.0f} px; ratio total/mayor-sin-huecos {p_total / p_main_f:.2f}")
# lo que se dibuja: el visor traza el contorno de cada nivel por separado (frontend/src/viewer/border.ts)
p_draw = sum(perimeter(m) for m in (high, nominal, low) if m.any())
print(f"línea dibujada ~ suma de perímetros por nivel: {p_draw:.0f} px (alto {perimeter(high):.0f}, nominal {perimeter(nominal):.0f})")
# envolventes con cierre de k px (3x3 iterado), huecos rellenos, el trozo mayor
res = {}
for k in (0, 2, 4, 8, 12, 16):
    c = ndi.binary_closing(np.pad(burned, k + 2), structure=E8, iterations=k)[k + 2:-k - 2, k + 2:-k - 2] if k else burned
    c = ndi.binary_fill_holes(c)
    l2, n2 = ndi.label(c, E8); s2 = np.bincount(l2.ravel()); s2[0] = 0
    env = l2 == s2.argmax()
    res[k] = env
    print(f"envolvente cierre {k:2d} px: perímetro {perimeter(env):.0f} px, área {env.sum()} px, quemado dentro {(burned & env).sum() / burned.sum():.1%}, ratio total/env {p_total / perimeter(env):.2f}")
np.savez_compressed(out, burned=burned, high=high, nominal=nominal, env8=res[8], env4=res[4], main=main)
