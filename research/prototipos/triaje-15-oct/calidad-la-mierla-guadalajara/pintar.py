# Pinta las capas de La Mierla sobre SWIR, True Color y Wildfires: vista entera reducida y recortes.
# Uso: pintar.py full | crop <nombre> x0 y0 x1 y1 escala [capas]
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

D = Path("data/reto/la-mierla-guadalajara")
O = Path("/tmp/triaje-15-oct/calidad-la-mierla-guadalajara")
P = "2026-07-21-00_00_2026-07-21-23_59_Sentinel-2_L2A_"
IMGS = {k: np.asarray(Image.open(D / f"{P}{v}.jpg").convert("RGB")) for k, v in
        [("swir", "SWIR"), ("tc", "True_color"), ("wf", "Wildfires")]}
M = np.load(O / "masks.npz")
H, W = M["burned"].shape

# Colores
C_BHIGH = (0, 255, 255)      # quemado probable (NBR < -0,25): cian
C_BNOM = (255, 255, 0)       # quemado posible: amarillo
C_BGAP = (255, 0, 255)       # lo que añade el cierre: magenta
C_BOUT = (0, 60, 255)        # contorno de toda el área quemada: azul
C_FHIGH = (255, 0, 0)        # fuego alto: rojo
C_FCLIP = (255, 140, 0)      # fuego bajo por 255 (clipped): naranja
C_FGROW = (255, 255, 255)    # fuego bajo por crecimiento + jpeg: blanco
C_SMOKE = (255, 255, 255)    # humo: contorno blanco

b_high = M["burned_level"] == 3
b_nom = M["burned"] & ~b_high & ~M["burned_gap"]
b_gap = M["burned_gap"]
f_high = M["fire_level"] == 3
f_clip = M["fire_clipped"]
f_grow = M["fire_growth"]
smoke = M["smoke"]
burned = M["burned"]
removed_char = M["removed_char"]
removed_far = M["removed_far"]

def edge(m):
    return m & ~ndi.binary_erosion(m, np.ones((3, 3), bool), border_value=0)

def compose(base, x0, y0, x1, y1, scale, layers):
    img = base[y0:y1, x0:x1].astype(np.float32)
    sl = (slice(y0, y1), slice(x0, x1))
    w, h = round((x1 - x0) * scale), round((y1 - y0) * scale)
    def down(m):  # fracción de cada píxel de salida
        if scale == 1:
            return m[sl].astype(np.float32)
        im = Image.fromarray((m[sl] * 255).astype(np.uint8))
        return np.asarray(im.resize((w, h), Image.BOX if scale < 1 else Image.NEAREST), np.float32) / 255
    out = np.asarray(Image.fromarray(img.astype(np.uint8)).resize((w, h), Image.LANCZOS), np.float32) if scale != 1 else img
    def fill(m, color, alpha):
        nonlocal out
        f = down(m)[..., None] * alpha
        out = out * (1 - f) + np.array(color, np.float32) * f
    def line(m, color, thick=1):
        nonlocal out
        f = down(m) > 0.5
        e = edge(f)
        if thick > 1:
            e = ndi.binary_dilation(e, iterations=thick - 1)
        out[e] = color
    def solid_any(m, color):
        nonlocal out
        f = down(m) > 0
        out[f] = color
    if "levels" in layers:
        fill(b_high, C_BHIGH, 0.35)
        fill(b_nom, C_BNOM, 0.35)
        fill(b_gap, C_BGAP, 0.8)
    if "outline" in layers:
        line(burned, C_BOUT, 2 if scale < 1 else 1)
    if "removed" in layers:
        fill(removed_char, (255, 128, 255), 0.7)
        fill(removed_far, (0, 255, 0), 0.9)
    if "smoke" in layers:
        line(smoke, C_SMOKE, 2)
    if "fire" in layers:
        solid_any(f_grow, C_FGROW)
        solid_any(f_clip, C_FCLIP)
        solid_any(f_high, C_FHIGH)
    pil = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
    if "firecircles" in layers:
        dr = ImageDraw.Draw(pil)
        lab, n = ndi.label(M["fire"][sl], np.ones((3, 3), bool))
        for cy, cx in ndi.center_of_mass(M["fire"][sl], lab, range(1, n + 1)):
            r = 9
            dr.ellipse([cx * scale - r, cy * scale - r, cx * scale + r, cy * scale + r], outline=(255, 0, 0), width=2)
    return pil

def grid(pil, x0, y0, scale, step):
    dr = ImageDraw.Draw(pil)
    for gx in range((x0 // step + 1) * step, x0 + int(pil.width / scale), step):
        X = (gx - x0) * scale
        dr.line([X, 0, X, 6], fill=(255, 255, 255), width=1)
        dr.text((X + 2, 2), str(gx), fill=(255, 255, 255))
    for gy in range((y0 // step + 1) * step, y0 + int(pil.height / scale), step):
        Y = (gy - y0) * scale
        dr.line([0, Y, 6, Y], fill=(255, 255, 255), width=1)
        dr.text((2, Y + 2), str(gy), fill=(255, 255, 255))
    return pil

if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "full":
        s = 1600 / W
        for key in ["swir", "tc"]:
            grid(compose(IMGS[key], 0, 0, W, H, s, ["levels", "outline", "smoke", "fire", "firecircles"]), 0, 0, s, 250).save(O / f"01_{key}_capas_1600.png")
        grid(compose(IMGS["wf"], 0, 0, W, H, s, ["outline", "fire", "firecircles"]), 0, 0, s, 250).save(O / "01_wf_contorno_fuego_1600.png")
        grid(compose(IMGS["swir"], 0, 0, W, H, s, ["outline", "removed"]), 0, 0, s, 250).save(O / "01_swir_quitado_1600.png")
    else:
        name, x0, y0, x1, y1, s = sys.argv[2], *map(int, sys.argv[3:7]), float(sys.argv[7])
        layers = sys.argv[8].split(",") if len(sys.argv) > 8 else ["levels", "outline", "smoke", "fire"]
        keys = sys.argv[9].split(",") if len(sys.argv) > 9 else ["swir", "tc"]
        step = 50 if (x1 - x0) <= 400 else 100
        for key in keys:
            grid(compose(IMGS[key], x0, y0, x1, y1, s, layers), x0, y0, s, step).save(O / f"{name}_{key}.png")
            # la misma zona sin capas, para comparar
            grid(compose(IMGS[key], x0, y0, x1, y1, s, []), x0, y0, s, step).save(O / f"{name}_{key}_limpia.png")
