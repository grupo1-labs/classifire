"""Recortes a resolución completa de los trozos lejos de EMSR900 y su NBR antes (16 jul) y el 26 jul (S2A)."""
import json, sys
from pathlib import Path
import numpy as np, rasterio
from PIL import Image, ImageDraw
from pyproj import Transformer
Image.MAX_IMAGE_PIXELS = None
REPO = Path('.')
M = json.loads(Path('/tmp/triaje-15-oct/ems-madrid/oficial-metricas.json').read_text())
A = json.loads(Path('/tmp/triaje-15-oct/analisis/madrid-avila-all/analysis.json').read_text())
img = Image.open(REPO / 'data/reto/madrid-avila/2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_True_color.jpg').convert('RGB')
top = M['far_burned_todo']['top'][:8]
tiles = []
for i, t in enumerate(top):
    cx, cy = t['centroid_px']; h = 160
    crop = img.crop((cx - h, cy - h, cx + h, cy + h))
    d = ImageDraw.Draw(crop); d.rectangle((h - 3, h - 3, h + 3, h + 3), outline=(255, 0, 255))
    d.text((4, 4), f"{i+1}: {t['ha']} ha {t['lonlat']}", fill=(255, 255, 0))
    tiles.append(crop)
W = Image.new('RGB', (4 * 320, 2 * 320))
for i, c in enumerate(tiles):
    W.paste(c, ((i % 4) * 320, (i // 4) * 320))
W.save('/tmp/triaje-15-oct/ems-madrid/oficial-trozos-lejos.png')
# NBR medio en un radio de 150 m del centroide, en las escenas descargadas (si cubren el punto).
for scene in ('2026-07-16_S2A', '2026-07-24_S2C', '2026-07-26_S2A', '2026-07-26_S2B'):
    p = REPO / f'data/external/sentinel2/sierra-oeste-2026/{scene}/bandas.tif'
    with rasterio.open(p) as s:
        desc = list(s.descriptions)
        tr = Transformer.from_crs('OGC:CRS84', s.crs, always_xy=True)
        out = []
        for t in top:
            x, y = tr.transform(*t['lonlat'])
            r, c = s.index(x, y)
            if not (0 <= r < s.height and 0 <= c < s.width):
                out.append('fuera'); continue
            win = rasterio.windows.Window(c - 7, r - 7, 15, 15)
            b = {d: s.read(desc.index(d) + 1, window=win, boundless=True, fill_value=0).astype(float) for d in ('B8A', 'B12')}
            nbr = (b['B8A'] - b['B12']) / np.maximum(b['B8A'] + b['B12'], 1e-6)
            ok = (b['B8A'] > 0)
            out.append(f"{np.nanmedian(nbr[ok]):+.2f}" if ok.any() else 'sin dato')
        print(scene, desc[:12] if scene.endswith('16_S2A') else '', out)
