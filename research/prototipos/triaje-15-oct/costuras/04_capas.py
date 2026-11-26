# Cuenta, en una banda alrededor de cada costura, los píxeles de cada capa (fuego activo,
# área quemada, humo) y cuántos bordes de la capa caen justo sobre la costura, frente a
# rectas paralelas de control. Capas: contours.pixel de analysis.json (all y none).
import json, numpy as np, csv
from rasterio.features import rasterize
from affine import Affine
from shapely.geometry import shape
H, W = 6141, 9930
OUT = '/tmp/triaje-15-oct/costuras/'
# Rectas de las costuras (03_hough): x = columna, y = fila, borde de píxel.
def xV(y): return 5980 + 0.012 * (y - 3870)          # vertical, toda la altura
def yH(x): return 1552 - 0.0165 * (x - 2950)         # horizontal, al oeste de la vertical
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
dV = (xx + 0.5) - xV(yy + 0.5)                        # + = al este
dH = (yy + 0.5) - yH(xx + 0.5)                        # + = al sur
west = dV < 0
allv = np.ones((H, W), bool)
del xx, yy


def masks(run):
    a = json.load(open(f'/tmp/triaje-15-oct/analisis/madrid-avila-{run}/analysis.json'))
    out = {}
    for L in a['layers']:
        union = np.zeros((H, W), bool)
        for f in L['contours']['pixel']['features']:
            p = f['properties']
            key = f"{L['kind']}:{p['level']}" + (f"({','.join(p['reasons'])})" if p['reasons'] else '')
            m = rasterize([(shape(f['geometry']), 1)], out_shape=(H, W), transform=Affine.identity(),
                          dtype='uint8').astype(bool)
            out[key] = m
            union |= m
        out[f"{L['kind']}:TODO"] = union
    return out


def stats(m, d, v, label):
    """Píxeles por banda de distancia a la costura y bordes sobre la costura frente a control."""
    r = {}
    def cnt(a, b): return int((m & v & (d >= a) & (d < b)).sum())
    r['pre50'] = cnt(-50, 0)
    r['post50'] = cnt(0, 50)
    r['ctl_pre'] = cnt(-150, -50) / 2   # por 50 px de anchura
    r['ctl_post'] = cnt(50, 150) / 2
    r['esperado'] = (r['ctl_pre'] + r['ctl_post']) / 2
    # transiciones de la máscara en la dirección perpendicular a la costura
    if label == 'V':
        tr = m[:, 1:] != m[:, :-1]; dd = (d[:, 1:] + d[:, :-1]) / 2; vv = v[:, 1:] & v[:, :-1]
    else:
        tr = m[1:, :] != m[:-1, :]; dd = (d[1:, :] + d[:-1, :]) / 2; vv = v[1:, :] & v[:-1, :]
    sel = tr & vv & (np.abs(dd) < 260)
    ds = dd[sel]
    def edges(c): return int((np.abs(ds - c) <= 1.5).sum())
    r['bordes_en_costura'] = edges(0)
    r['bordes_control'] = [edges(c) for c in (-200, -100, 100, 200)]
    return r


rows = []
for run in ('all', 'none'):
    ms = masks(run)
    prof = []
    for key, m in ms.items():
        for label, d, valid in (('V', dV, allv), ('H', dH, west)):
            s = stats(m, d, valid, label)
            rows.append(dict(run=run, capa=key, costura=label,
                             **{k: (str(v) if isinstance(v, list) else v) for k, v in s.items()}))
            print(run, key, label, s, flush=True)
            sel = m & valid & (np.abs(d) < 300)
            h, _ = np.histogram(d[sel], bins=np.arange(-300, 301, 10))
            prof.append([run, key, label] + h.tolist())
    with open(OUT + f'04_perfil_{run}.csv', 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['run', 'capa', 'costura'] + [f'{b}..{b + 10}' for b in range(-300, 300, 10)])
        w.writerows(prof)
with open(OUT + '04_capas.csv', 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
