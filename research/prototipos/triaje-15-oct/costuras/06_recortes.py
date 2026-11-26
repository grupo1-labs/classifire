# Evidencia visual: vista general con las costuras y las capas, y recortes a resolución completa
# (True Color y SWIR lado a lado; el realce de contraste solo es para ver el salto).
import json, numpy as np
from PIL import Image, ImageDraw
from rasterio.features import rasterize
from affine import Affine
from shapely.geometry import shape
from scipy import ndimage as ndi
Image.MAX_IMAGE_PIXELS = None
D = 'data/reto/madrid-avila/'
TC = D + '2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_True_color.jpg'
SW = D + '2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_SWIR.jpg'
OUT = '/tmp/triaje-15-oct/costuras/'
H, W = 6141, 9930
def xV(y): return 5980 + 0.012 * (y - 3870)
def yH(x): return 1552 - 0.0165 * (x - 2950)
XJ = 5952.4; YJ = yH(XJ)  # cruce
tc = Image.open(TC).convert('RGB'); sw = Image.open(SW).convert('RGB')
an = json.load(open('/tmp/triaje-15-oct/analisis/madrid-avila-all/analysis.json'))
COL = {'active_fire': (255, 140, 0), 'burned_area': (230, 20, 20), 'smoke': (0, 220, 255)}
masks = {}
for L in an['layers']:
    geoms = [(shape(f['geometry']), 1) for f in L['contours']['pixel']['features']]
    masks[L['kind']] = rasterize(geoms, out_shape=(H, W), transform=Affine.identity(), dtype='uint8').astype(bool)

def outline(m):
    return m & ~ndi.binary_erosion(m)

# 1) Vista general a 1/5 con las costuras (amarillo) y los contornos de las capas
f = 5
ov = np.asarray(tc.resize((W // f, H // f), Image.BILINEAR)).copy()
for k in ('smoke', 'burned_area', 'active_fire'):
    small = masks[k][::f, ::f][:H // f, :W // f]
    ov[outline(small) if k != 'active_fire' else ndi.binary_dilation(small, iterations=1)] = COL[k]
img = Image.fromarray(ov); d = ImageDraw.Draw(img)
d.line([(xV(0) / f, 0), (xV(H) / f, H / f)], fill=(255, 255, 0), width=2)
d.line([(0, yH(0) / f), (XJ / f, YJ / f)], fill=(255, 255, 0), width=2)
d.text((xV(300) / f + 6, 20), 'costura vertical (E 409 800 UTM 30N)', fill=(255, 255, 0))
d.text((40, yH(0) / f - 16), 'costura horizontal (N 4 500 000)', fill=(255, 255, 0))
img.save(OUT + 'R0_vista_costuras_capas.png')

# 2) Recortes a resolución completa: TC | TC con contraste | SWIR, con la costura marcada en un borde
def stretch(a):
    a = a.astype(np.float32); lo, hi = np.percentile(a, (2, 98), axis=(0, 1))
    return np.clip((a - lo) / (hi - lo + 1e-6) * 255, 0, 255).astype(np.uint8)
def crop(name, box, draw_layers=False):
    c0, r0, c1, r1 = box
    a = np.asarray(tc.crop(box)); b = np.asarray(sw.crop(box))
    s = stretch(a)
    panels = [a.copy(), s, b.copy()]
    if draw_layers:
        for p in (panels[0], panels[2]):
            for k in ('smoke', 'burned_area', 'active_fire'):
                o = outline(masks[k][r0:r1, c0:c1]); p[o] = COL[k]
    out = np.concatenate([np.pad(p, ((0, 0), (0, 6), (0, 0)), constant_values=255) for p in panels], axis=1)
    im = Image.fromarray(out); dd = ImageDraw.Draw(im)
    wpan = (c1 - c0) + 6
    for i in range(3):  # marcas de la costura en el borde de cada panel (no tapan la costura)
        for y in (0, r1 - r0 - 1):
            x = xV(r0 + y) - c0
            if 0 <= x < c1 - c0:
                dd.line([(i * wpan + x, y - 12 if y else 0), (i * wpan + x, y if y else 12)], fill=(255, 255, 0), width=3)
        for x in (0, c1 - c0 - 1):
            y = yH(c0 + x) - r0
            if 0 <= y < r1 - r0 and c0 + x < XJ:
                dd.line([(i * wpan + (x - 12 if x else 0), y), (i * wpan + (x if x else 12), y)], fill=(255, 255, 0), width=3)
    im.save(OUT + name)
import sys
if '--todo' in sys.argv:
    crop('R1_cruce_costuras.png', (5650, 1250, 6250, 1750))
    crop('R2_vertical_y2400.png', (5730, 2250, 6230, 2650))
    crop('R3_horizontal_x5400.png', (5100, 1300, 5700, 1700))
    crop('R4_horizontal_x400.png', (100, 1400, 700, 1800))

# 3) Los trozos de área quemada a ±50 px de la vertical: dónde están
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
dV = (xx + 0.5) - xV(yy + 0.5)
near = masks['burned_area'] & (np.abs(dV) < 50)
lab, n = ndi.label(masks['burned_area'], structure=np.ones((3, 3)))
ids = np.unique(lab[near]); ids = ids[ids > 0]
print('trozos de área quemada que tocan ±50 px de la vertical:', len(ids))
objs = ndi.find_objects(lab)
for i in ids:
    sl = objs[i - 1]
    sz = int((lab[sl] == i).sum())
    print(f'  trozo {i}: filas {sl[0].start}-{sl[0].stop} cols {sl[1].start}-{sl[1].stop} px={sz} '
          f'cruza={bool(((lab == i) & (dV < 0)).any() and ((lab == i) & (dV >= 0)).any())}')
if len(ids):
    sl = ndi.find_objects(np.isin(lab, ids).astype(np.int32))[0]
    cy = (sl[0].start + sl[0].stop) // 2; cx = (sl[1].start + sl[1].stop) // 2
    crop('R5_area_quemada_en_vertical.png', (cx - 250, cy - 200, cx + 250, cy + 200), draw_layers=True)
