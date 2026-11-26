# ¿Está bien situado el registro? Las costuras caen en E≈409 650 y N≈4 499 870 (UTM 30N), unos
# 140 m dentro de los bordes de la tesela 30TUK (E 409 800, N 4 500 000). O el mosaico recorta el borde,
# o el registro está desplazado. Prueba independiente: correlación de la True Color oficial (situada con
# el registro) con la escena S2A de 20 m (UTM exacto), desplazando la muestra dE, dN.
import json, numpy as np, rasterio
from PIL import Image
from rasterio.warp import transform as wt
Image.MAX_IMAGE_PIXELS = None
D = 'data/reto/madrid-avila/'
TC = D + '2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_True_color.jpg'
an = json.load(open('/tmp/triaje-15-oct/analisis/madrid-avila-all/analysis.json'))
T = an['georeference']['transform']
g = np.asarray(Image.open(TC).convert('L')).astype(np.float32)
with rasterio.open('data/external/sentinel2/sierra-oeste-2026/2026-07-26_S2A/true_color.tif') as s:
    ref = s.read()[:3].astype(np.float32).mean(0); tr = s.transform; crs = s.crs
out = []
for name, (r0, r1, c0, c1) in (('norte del fuego r2000-3000 c1000-5000', (2000, 3000, 1000, 5000)),
                                ('sur r4600-5800 c4200-5900', (4600, 5800, 4200, 5900))):
    st = 4
    rr, cc = np.mgrid[r0:r1:st, c0:c1:st]
    rr = rr.ravel(); cc = cc.ravel()
    off = g[r0:r1, c0:c1].reshape((r1 - r0) // st, st, (c1 - c0) // st, st).mean((1, 3)).ravel()
    x = cc + st / 2; y = rr + st / 2
    lon = T[0] * x + T[1] * y + T[2]; lat = T[3] * x + T[4] * y + T[5]
    E, N = map(np.array, wt('EPSG:4326', crs, lon.tolist(), lat.tolist()))
    inv = ~tr
    best = None
    grid = {}
    for dE in range(-300, 301, 10):
        for dN in range(-300, 301, 10):
            col, row = inv * (E + dE, N + dN)
            col = np.floor(col).astype(int); row = np.floor(row).astype(int)
            ok = (row >= 0) & (row < ref.shape[0]) & (col >= 0) & (col < ref.shape[1])
            v = ref[row[ok], col[ok]]
            c = float(np.corrcoef(off[ok], v)[0, 1])
            grid[(dE, dN)] = c
            if best is None or c > best[0]:
                best = (c, dE, dN)
    s = f'{name}: mejor corr {best[0]:.3f} con dE={best[1]} m, dN={best[2]} m; corr sin desplazar {grid[(0, 0)]:.3f}; con (+150, +130): {grid[(150, 130)]:.3f}'
    print(s); out.append(s)
open('/tmp/triaje-15-oct/costuras/08_desfase_registro.txt', 'w').write('\n'.join(out))
