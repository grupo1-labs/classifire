# Busca la recta de cada costura como el máximo de un "Hough" del salto radiométrico:
# D(x, r) = media de W filas debajo de r - media de W filas encima (por canal);
# puntuación(r0, pendiente) = |mediana sobre x de D(x, r0 + pendiente*(x - x0))|, sumada en canales.
import numpy as np, json
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
D = 'data/reto/madrid-avila/'
TC = D + '2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_True_color.jpg'
SW = D + '2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_SWIR.jpg'
OUT = '/tmp/triaje-15-oct/costuras/'
W = 6
SLOPES = np.round(np.arange(-0.03, 0.0301, 0.0005), 4)

def dmap(a, r0, r1, x0, x1):
    blk = a[r0 - W:r1 + W, x0:x1, :].astype(np.float32)
    cs = np.cumsum(np.pad(blk, ((1, 0), (0, 0), (0, 0))), axis=0)
    idx = np.arange(W, blk.shape[0] - W + 1)
    return ((cs[idx + W] - cs[idx]) - (cs[idx] - cs[idx - W])) / W  # (r1-r0+1, x, 3); fila r0 + i

def hough(a, r0, r1, x0, x1):
    d = dmap(a, r0, r1, x0, x1)
    nr, nx = d.shape[0], d.shape[1]
    xs = np.arange(nx); xc = nx // 2
    best = None
    for s in SLOPES:
        off = np.round(s * (xs - xc)).astype(int)
        rows = np.arange(nr)[:, None] + off[None, :]
        ok = (rows >= 0) & (rows < nr)
        rows = np.clip(rows, 0, nr - 1)
        g = d[rows, xs[None, :], :]  # (nr, nx, 3)
        g = np.where(ok[..., None], g, np.nan)
        med = np.nanmedian(g, axis=1)  # (nr, 3)
        sc = np.abs(med).sum(axis=1)
        j = int(np.nanargmax(sc))
        if best is None or sc[j] > best[0]:
            # contraste: segundo máximo lejos (> 10 filas) con la misma pendiente
            sc2 = sc.copy(); sc2[max(0, j - 10):j + 11] = 0
            best = (float(sc[j]), float(s), r0 + j, x0 + xc, med[j].round(1).tolist(), float(np.nanmax(sc2)))
    return best  # (puntuación, pendiente, fila en x0+xc, x0+xc, salto RGB, 2º máximo)

tc = np.asarray(Image.open(TC).convert('RGB'))
sw = np.asarray(Image.open(SW).convert('RGB'))
res = {}
lines = []
for name, a in (('TC', tc), ('SWIR', sw)):
    at = np.transpose(a, (1, 0, 2))
    for lab, arr, r0, r1, x0, x1 in (
        ('H_izq x0-5900', a, 1350, 1700, 0, 5900),
        ('H_der x6050-9930', a, 1250, 1750, 6050, 9930),
        ('V_abajo y1600-6141', at, 5800, 6150, 1600, 6141),
        ('V_arriba y0-1400', at, 5700, 6150, 0, 1400),
    ):
        b = hough(arr, r0, r1, x0, x1)
        s = f'{name} {lab}: punt={b[0]:.1f} (2º lejos {b[5]:.1f}) pendiente={b[1]} pos={b[2]} en {b[3]} salto={b[4]}'
        print(s); lines.append(s)
        res[f'{name} {lab}'] = b
open(OUT + '03_hough.txt', 'w').write('\n'.join(lines))
json.dump(res, open(OUT + '03_hough.json', 'w'), indent=1)
