# Zoom ×6 sobre el trozo de área quemada que cruza la costura vertical (filas 5277-5291, cols 5986-6009).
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
c0, r0, c1, r1 = 5937, 5234, 6057, 5334
panels = []
for run in ('all', 'none'):
    an = json.load(open(f'/tmp/triaje-15-oct/analisis/madrid-avila-{run}/analysis.json'))
    L = [l for l in an['layers'] if l['kind'] == 'burned_area'][0]
    feats = L['contours']['pixel']['features']
    m = rasterize([(shape(f['geometry']), 1) for f in feats], out_shape=(H, W), transform=Affine.identity(), dtype='uint8').astype(bool)[r0:r1, c0:c1]
    for src in (TC, SW):
        a = np.asarray(Image.open(src).convert('RGB').crop((c0, r0, c1, r1))).copy()
        o = m & ~ndi.binary_erosion(m)
        a[o] = (255, 0, 0)
        im = Image.fromarray(a).resize(((c1 - c0) * 6, (r1 - r0) * 6), Image.NEAREST)
        d = ImageDraw.Draw(im)
        d.line([((xV(r0) - c0) * 6, 0), ((xV(r1) - c0) * 6, (r1 - r0) * 6)], fill=(255, 255, 0), width=1)
        d.text((6, 6), f'{run} {"TC" if src == TC else "SWIR"}', fill=(255, 255, 0))
        panels.append(np.asarray(im))
top = np.concatenate([panels[0], np.full((panels[0].shape[0], 8, 3), 255, np.uint8), panels[1]], axis=1)
bot = np.concatenate([panels[2], np.full((panels[2].shape[0], 8, 3), 255, np.uint8), panels[3]], axis=1)
Image.fromarray(np.concatenate([top, np.full((8, top.shape[1], 3), 255, np.uint8), bot], axis=0)).save(OUT + 'R6_zoom_trozo_en_vertical.png')
