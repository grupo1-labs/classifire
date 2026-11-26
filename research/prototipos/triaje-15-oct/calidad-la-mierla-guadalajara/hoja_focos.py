# Hoja de recortes 4x de focos: Wildfires | SWIR | True Color, con nuestro fuego (rojo) y el de Wildfires (cian).
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
O = Path("/tmp/triaje-15-oct/calidad-la-mierla-guadalajara")
D = Path("data/reto/la-mierla-guadalajara")
P = "2026-07-21-00_00_2026-07-21-23_59_Sentinel-2_L2A_"
M = np.load(O / "masks.npz"); wfire = np.load(O / "wf_fire.npy")
imgs = [np.asarray(Image.open(D / f"{P}{k}.jpg").convert("RGB")) for k in ["Wildfires", "SWIR", "True_color"]]
pts = [tuple(map(int, p.split(","))) for p in sys.argv[2:]]
half, s = 30, 4
H, W = M["fire"].shape
def edge(m): return m & ~ndi.binary_erosion(m, np.ones((3,3),bool), border_value=0)
tiles = []
for (x, y) in pts:
    x0, y0 = max(0, x - half), max(0, y - half); x1, y1 = min(W, x + half), min(H, y + half)
    row = []
    for k, im in enumerate(imgs):
        crop = im[y0:y1, x0:x1]
        big = np.asarray(Image.fromarray(crop).resize(((x1-x0)*s, (y1-y0)*s), Image.NEAREST)).copy()
        if k > 0:
            for m, col in [(M["fire"], (255, 0, 0)), (wfire, (0, 255, 255))]:
                mm = np.kron(m[y0:y1, x0:x1], np.ones((s, s), bool))
                big[edge(mm)] = col
        t = Image.fromarray(big); ImageDraw.Draw(t).text((3, 3), f"{['WF','SWIR','TC'][k]} ({x},{y})", fill=(255,255,255))
        row.append(t)
    tiles.append(row)
tw, th = 2 * half * s, 2 * half * s
sheet = Image.new("RGB", (3 * tw + 8, len(tiles) * (th + 4)), (40, 40, 40))
for r, row in enumerate(tiles):
    for c, t in enumerate(row):
        sheet.paste(t, (c * (tw + 4), r * (th + 4)))
sheet.save(O / f"{sys.argv[1]}.png"); print(sheet.size)
