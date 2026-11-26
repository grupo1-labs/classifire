"""Cabeza oeste (x 650-1250, y 4350-5050): NBR, B8A y lo marcado, para ver si la mancha oscura es quemado."""
import numpy as np
from PIL import Image, ImageDraw

Image.MAX_IMAGE_PIXELS = None
REPO = "."
SW = f"{REPO}/data/reto/madrid-avila/2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_SWIR.jpg"
O = np.load("/tmp/triaje-15-oct/verificar-madrid-avila/oeste.npz")
nbr, smoke, ba, aoi, b8a, b12, b04 = (O[k] for k in ("nbr", "smoke", "ba", "aoi", "b8a", "b12", "b04"))
sw = np.asarray(Image.open(SW).crop((650, 4350, 1250, 5050)).convert("RGB"))
HA = 12.346044069818078**2 / 1e4


def edge(m):
    return m & ~(np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1))


# NBR en color: rojo < -0,1, naranja -0,1..0, amarillo 0..0,1, verde claro 0,1..0,25, verde oscuro > 0,25
col = np.zeros(nbr.shape + (3,), np.uint8)
col[nbr >= 0.25] = (0, 110, 0)
col[(nbr >= 0.1) & (nbr < 0.25)] = (120, 200, 90)
col[(nbr >= 0) & (nbr < 0.1)] = (240, 230, 60)
col[(nbr >= -0.1) & (nbr < 0)] = (255, 140, 0)
col[nbr < -0.1] = (200, 0, 0)
for m, c in ((ba, (0, 255, 255)), (smoke, (255, 255, 255)), (aoi, (255, 0, 255))):
    col[edge(m)] = c
s2 = sw.copy()
s2[edge(ba)] = (0, 255, 255)
s2[edge(aoi)] = (255, 0, 255)
canvas = Image.new("RGB", (1210, 718), (30, 30, 30))
canvas.paste(Image.fromarray(s2), (0, 18))
canvas.paste(Image.fromarray(col), (610, 18))
ImageDraw.Draw(canvas).text((4, 2), "x 650-1250 y 4350-5050: SWIR (cian=BA, magenta=AOI EMS) | NBR rojo<-0,1 naranja<0 amarillo<0,1 verde claro<0,25; blanco=humo", fill=(255, 255, 255))
canvas.save("/tmp/triaje-15-oct/verificar-madrid-avila/oeste_nbr.png")
out = ~aoi
for lo, hi in ((-1, -0.1), (-0.1, 0), (0, 0.1), (0.1, 0.2), (0.2, 0.3), (0.3, 1)):
    m = (nbr >= lo) & (nbr < hi)
    print(f"NBR [{lo},{hi}): todo {m.sum()*HA:.0f} ha, fuera AOI {(m & out).sum()*HA:.0f} ha, fuera AOI bajo humo {(m & out & smoke).sum()*HA:.0f} ha")
