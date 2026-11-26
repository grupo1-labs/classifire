"""Recortes a resolución completa: SWIR, SWIR con AF (azul=bajo, rojo=alto) y BA (amarillo), y True Color.
Uso: recortes.py nombre x y medio [zoom]"""
import sys
import numpy as np
from PIL import Image, ImageDraw

Image.MAX_IMAGE_PIXELS = None
REPO = "."
SW = f"{REPO}/data/reto/madrid-avila/2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_SWIR.jpg"
TC = f"{REPO}/data/reto/madrid-avila/2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_True_color.jpg"
OUT = "/tmp/triaje-15-oct/verificar-madrid-avila"
S = np.load(f"{OUT}/estado.npz")
af, lvl, ba = S["af_mask"], S["af_level"], S["ba_mask"]
sw = Image.open(SW)
tc = Image.open(TC)
jobs = [a.split(":") for a in sys.argv[1:]]
for name, x, y, half, *z in jobs:
    x, y, half = int(x), int(y), int(half)
    zoom = int(z[0]) if z else 1
    x0, y0, x1, y1 = max(x - half, 0), max(y - half, 0), min(x + half, 9930), min(y + half, 6141)
    s = np.asarray(sw.crop((x0, y0, x1, y1)).convert("RGB")).copy()
    t = np.asarray(tc.crop((x0, y0, x1, y1)).convert("RGB")).copy()
    o = s.copy()
    bam = ba[y0:y1, x0:x1]
    # borde del área quemada en amarillo
    edge = bam & ~(np.roll(bam, 1, 0) & np.roll(bam, -1, 0) & np.roll(bam, 1, 1) & np.roll(bam, -1, 1))
    o[edge] = (255, 255, 0)
    a = af[y0:y1, x0:x1]
    l = lvl[y0:y1, x0:x1]
    o[a & (l == 1)] = (0, 80, 255)
    o[a & (l == 3)] = (255, 0, 255)
    panels = [Image.fromarray(p).resize(((x1 - x0) * zoom, (y1 - y0) * zoom), Image.NEAREST) for p in (s, o, t)]
    w, h = panels[0].size
    canvas = Image.new("RGB", (3 * w + 20, h + 18), (30, 30, 30))
    d = ImageDraw.Draw(canvas)
    for i, p in enumerate(panels):
        canvas.paste(p, (i * (w + 10), 18))
    d.text((4, 2), f"{name} x {x0}-{x1} y {y0}-{y1} zoom {zoom}: SWIR | AF azul=bajo magenta=alto, BA amarillo | TC", fill=(255, 255, 255))
    canvas.save(f"{OUT}/{name}.png")
    print(name, canvas.size, "AF px", int(a.sum()), "alto", int((a & (l == 3)).sum()))
