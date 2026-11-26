# Localiza con precisión la costura horizontal (~fila 1500) y la vertical (~columna 5950).
# Por tiras de 100 px: mediana sobre la tira del salto entre la media de 4 filas (o columnas)
# a cada lado; la posición es el máximo de |salto|. Lo hace en la True Color y en la SWIR.
import numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
D = 'data/reto/madrid-avila/'
TC = D + '2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_True_color.jpg'
SW = D + '2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_SWIR.jpg'
OUT = '/tmp/triaje-15-oct/costuras/'
tc = np.asarray(Image.open(TC).convert('RGB')).astype(np.float32)
sw = np.asarray(Image.open(SW).convert('RGB')).astype(np.float32)
K = 4

def hseam(a, r0, r1, x0, x1, strip=100):
    """Para cada tira de columnas, la fila (frontera entre r y r+1) con más |salto|."""
    res = []
    for xs in range(x0, x1 - strip + 1, strip):
        blk = a[r0 - K:r1 + K, xs:xs + strip, :]  # (h, strip, 3)
        cs = np.cumsum(np.pad(blk, ((1, 0), (0, 0), (0, 0))), axis=0)
        # media de las K filas de debajo menos la de las K de encima de cada frontera
        n = blk.shape[0]
        idx = np.arange(K, n - K + 1)  # frontera antes de la fila idx (local)
        below = (cs[idx + K] - cs[idx]) / K
        above = (cs[idx] - cs[idx - K]) / K
        step = np.median(below - above, axis=1)  # (len(idx), 3) mediana sobre la tira
        mag = np.abs(step).sum(axis=1)
        j = int(np.argmax(mag))
        # nitidez: segundo máximo fuera de ±K
        m2 = mag.copy(); m2[max(0, j - K):j + K + 1] = 0
        res.append((xs + strip // 2, r0 - K + idx[j], step[j].round(1).tolist(), round(float(mag[j]), 1), round(float(m2.max()), 1)))
    return res

def vseam(a, c0, c1, y0, y1, strip=100):
    r = hseam(np.transpose(a, (1, 0, 2)), c0, c1, y0, y1, strip)
    return r

lines = []
def out(s):
    print(s); lines.append(s)

for name, a in (('TC', tc), ('SWIR', sw)):
    out(f'== {name}: costura horizontal (frontera entre fila r-1 y r), filas 1350-1650, x 0..9930')
    out('x_centro, fila r, salto RGB (abajo - arriba), |salto|, 2º máximo')
    for t in hseam(a, 1350, 1650, 0, 9930, 200):
        out(str(t))
    out(f'== {name}: costura vertical (frontera entre col c-1 y c), cols 5750-6150, y 1300..6141')
    out('y_centro, columna c, salto RGB (derecha - izquierda), |salto|, 2º máximo')
    for t in vseam(a, 5750, 6150, 1300, 6141, 200):
        out(str(t))
open(OUT + '02_localizar.txt', 'w').write('\n'.join(lines))
