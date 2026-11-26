# Efectos de las costuras:
# 1) reflectancia a cada lado (escena del backend: B02, B04, B8A, B12, NBR y el residuo azul del humo);
# 2) continuidad geométrica (correlación cruzada de los perfiles a ambos lados, desplazamiento en px);
# 3) ¿de qué pasada es cada lado? Correlación con las escenas S2A (11:20) y S2B (11:10) descargadas.
import json, sys, numpy as np
from pathlib import Path
sys.path.insert(0, 'backend/src')
from wildfire.inputs.png_pair import InputFile
from wildfire.inputs.dispatch import load
from wildfire.core.detectors.smoke import _clear_line

D = Path('data/reto/madrid-avila/')
TC = D / '2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_True_color.jpg'
SW = D / '2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_SWIR.jpg'
OUT = '/tmp/triaje-15-oct/costuras/'
H, W = 6141, 9930
def xV(y): return 5980 + 0.012 * (y - 3870)
def yH(x): return 1552 - 0.0165 * (x - 2950)
log = []
def out(s=''):
    print(s, flush=True); log.append(str(s))

scene = load([InputFile(TC.name, TC.read_bytes()), InputFile(SW.name, SW.read_bytes())])
b = {k: np.asarray(v) for k, v in scene.bands.items()}
out(f'bandas: {sorted(b)}  valid={scene.valid.mean():.4f}')
a, m = _clear_line(b['B04'], b['B02'], scene.valid)
res = b['B02'] - (a + m * b['B04'])
nbr = (b['B8A'] - b['B12']) / (b['B8A'] + b['B12'] + 1e-9)
fields = {'B02': b['B02'], 'B04': b['B04'], 'B8A': b['B8A'], 'B12': b['B12'], 'NBR': nbr, 'res_azul': res}

yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
dV = (xx + 0.5) - xV(yy + 0.5)
dH = (yy + 0.5) - yH(xx + 0.5)
west = dV < 0
del xx, yy

# 1) Salto en la costura (bandas de 20 px a cada lado) frente al salto entre dos bandas de control
def side_stats(d, valid, segs):
    for name, (lo, hi, axis_coord) in segs.items():
        out(f'  tramo {name}')
        for fn, f in fields.items():
            def med(a_, b_):
                sel = valid & (d >= a_) & (d < b_) & lo & hi
                return float(np.median(f[sel]))
            s = med(0, 20) - med(-20, 0)
            c1 = med(-100, -80) - med(-120, -100)
            c2 = med(100, 120) - med(80, 100)
            extra = ''
            if fn == 'res_azul':
                fr = lambda a_, b_: float(((res > 0.05) & valid & (d >= a_) & (d < b_) & lo & hi).sum() /
                                          max(1, (valid & (d >= a_) & (d < b_) & lo & hi).sum()))
                extra = f'  frac(res>0,05): -50..0 {fr(-50, 0):.4f} | 0..50 {fr(0, 50):.4f}'
            if fn == 'NBR':
                fr = lambda a_, b_: float(((nbr < -0.1) & valid & (d >= a_) & (d < b_) & lo & hi).sum() /
                                          max(1, (valid & (d >= a_) & (d < b_) & lo & hi).sum()))
                extra = f'  frac(NBR<-0,1): -50..0 {fr(-50, 0):.4f} | 0..50 {fr(0, 50):.4f}'
            out(f'    {fn:9s} salto costura {s:+.4f}   saltos control {c1:+.4f} {c2:+.4f}{extra}')

ys = np.arange(H)[:, None] * np.ones((1, W), np.float32)
xs = np.ones((H, 1), np.float32) * np.arange(W)[None, :]
v = scene.valid
out('== Costura vertical (+ = este)')
side_stats(dV, v, {
    'y 0-1500 (norte)': (ys < 1500, np.ones((H, W), bool), None),
    'y 1600-6141 (sur)': (ys >= 1600, np.ones((H, W), bool), None),
})
out('== Costura horizontal (+ = sur), al oeste de la vertical')
side_stats(dH, v & west, {
    'x 0-3000': (xs < 3000, np.ones((H, W), bool), None),
    'x 3000-5900': (xs >= 3000, xs < 5900, None),
})

# 2) Continuidad geométrica: desplazamiento a lo largo de la costura que mejor alinea el perfil
# de la columna (o fila) de un lado con la del otro. Gris de la True Color, derivada.
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
g = np.asarray(Image.open(TC).convert('L')).astype(np.float32)
def shift_profile(p, q, maxlag=6):
    p = np.diff(p); q = np.diff(q)
    p = (p - p.mean()) / (p.std() + 1e-9); q = (q - q.mean()) / (q.std() + 1e-9)
    lags = range(-maxlag, maxlag + 1)
    cc = [float(np.mean(p[max(0, l):len(p) + min(0, l)] * q[max(0, -l):len(q) - max(0, l)])) for l in lags]
    j = int(np.argmax(cc)); return list(lags)[j], round(cc[j], 3), round(cc[maxlag], 3)
out('== Continuidad geométrica (desplazamiento en px que maximiza la correlación; 0 = continuo)')
for name, seg, off in (('V', (100, 6040), (-2, 1)), ('V control -100', (100, 6040), (-102, -99))):
    for y0 in range(seg[0], seg[1], 1000):
        yr = np.arange(y0, min(y0 + 1000, seg[1]))
        cA = np.floor(xV(yr + 0.5)).astype(int) + off[0]; cB = np.floor(xV(yr + 0.5)).astype(int) + off[1]
        out(f'  {name} y {y0}-{yr[-1]}: lag, cc_max, cc_0 = {shift_profile(g[yr, cA], g[yr, cB])}')
for name, off in (('H', (-2, 1)), ('H control -100', (-102, -99))):
    for x0 in range(0, 5900, 1000):
        xr = np.arange(x0, min(x0 + 1000, 5900))
        rA = np.floor(yH(xr + 0.5)).astype(int) + off[0]; rB = np.floor(yH(xr + 0.5)).astype(int) + off[1]
        out(f'  {name} x {x0}-{xr[-1]}: lag, cc_max, cc_0 = {shift_profile(g[rA, xr], g[rB, xr])}')

# 3) ¿Qué pasada? Muestras de la True Color oficial frente a las escenas S2A y S2B de 20 m.
import rasterio
from rasterio.warp import transform as wtransform
an = json.load(open('/tmp/triaje-15-oct/analisis/madrid-avila-all/analysis.json'))
T = an['georeference']['transform']  # lon = T0*x + T1*y + T2 ; lat = T3*x + T4*y + T5 (x, y de borde)
tc = np.asarray(Image.open(TC).convert('RGB')).astype(np.float32)
S = 'data/external/sentinel2/sierra-oeste-2026/'
scenes = {}
for p in ('2026-07-26_S2A', '2026-07-26_S2B', '2026-07-24_S2C'):
    with rasterio.open(S + p + '/true_color.tif') as src:
        scenes[p] = (src.read().astype(np.float32), src.transform, src.crs)
def sample(region, step, win):
    r0, r1, c0, c1 = region
    rr, cc = np.mgrid[r0:r1:step, c0:c1:step]
    rr = rr.ravel(); cc = cc.ravel()
    xc = cc + step / 2; yc = rr + step / 2
    lon = T[0] * xc + T[1] * yc + T[2]; lat = T[3] * xc + T[4] * yc + T[5]
    off = np.stack([tc[r:r + step, c:c + step].reshape(-1, 3).mean(0) for r, c in zip(rr, cc)])
    res_ = {}
    for p, (arr, tr, crs) in scenes.items():
        ex, ny = wtransform('EPSG:4326', crs, lon.tolist(), lat.tolist())
        inv = ~tr
        col, row = inv * (np.array(ex), np.array(ny))
        col = np.floor(col).astype(int); row = np.floor(row).astype(int)
        ok = (row >= win) & (row < arr.shape[1] - win) & (col >= win) & (col < arr.shape[2] - win)
        vals = np.full((len(rr), 3), np.nan, np.float32)
        for i in np.flatnonzero(ok):
            vals[i] = arr[:3, row[i] - win:row[i] + win + 1, col[i] - win:col[i] + win + 1].reshape(3, -1).mean(1)
        res_[p] = vals
    return off, res_
def corr(a_, b_):
    ok = np.isfinite(a_) & np.isfinite(b_)
    return float(np.corrcoef(a_[ok], b_[ok])[0, 1]), int(ok.sum())
out('== ¿Qué pasada? correlación (por canal R, G, B) de la True Color oficial con cada escena de 20 m')
for name, region, step, win in (
    ('SO (30TUK) zona del humo r4100-5900 c800-4000', (4100, 5900, 800, 4000), 16, 1),
    ('SO (30TUK) sin humo r2000-3000 c1000-5000', (2000, 3000, 1000, 5000), 16, 1),
    ('E de la vertical (30TVK) r1900-4900 c6000-6072', (1900, 4900, 6000, 6072), 8, 0),
    ('O de la vertical, misma franja r1900-4900 c5880-5952', (1900, 4900, 5880, 5952), 8, 0),
):
    off, rs = sample(region, step, win)
    out(f'  {name}:')
    for p, vals in rs.items():
        cs = [corr(off[:, k], vals[:, k]) for k in range(3)]
        out(f'    {p}: ' + '  '.join(f'{c:.3f}' for c, _ in cs) + f'   (n={cs[0][1]})')
open(OUT + '05_efectos.txt', 'w').write('\n'.join(log))
