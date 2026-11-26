# Localiza las costuras del mosaico en la True Color y la SWIR de Ávila-Madrid.
# Idea: una costura es un salto radiométrico nítido y largo. La mediana, por tiras,
# de la diferencia entre filas (o columnas) vecinas es ~0 en una imagen natural y
# se separa de 0 en la fila (o columna) de la costura.
import sys, numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
D = 'data/reto/madrid-avila/'
TC = D + '2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_True_color.jpg'
SW = D + '2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_SWIR.jpg'
OUT = '/tmp/triaje-15-oct/costuras/'
CACHE = OUT
import os

def load(p, name):
    return np.asarray(Image.open(p).convert('RGB'))

tc = load(TC, 'tc'); sw = load(SW, 'sw')
print('tc', tc.shape, 'sw', sw.shape)
# vistas reducidas para mirar
for a, n in ((tc, 'tc'), (sw, 'sw')):
    Image.fromarray(np.asarray(a)).resize((1986, 1228), Image.LANCZOS).save(OUT + f'vista_{n}_x5.png')

def steps(a, axis, strip):
    g = np.asarray(a, dtype=np.int16).sum(axis=2)  # suma de canales
    if axis == 0:   # costura horizontal: diferencia entre filas
        d = g[1:, :] - g[:-1, :]
        n = d.shape[1] // strip
        m = np.median(d[:, :n * strip].reshape(d.shape[0], n, strip), axis=2)
        return m  # (filas-1, tiras)
    else:
        d = g[:, 1:] - g[:, :-1]
        n = d.shape[0] // strip
        m = np.median(d[:n * strip, :].reshape(n, strip, d.shape[1]), axis=1)
        return m.T  # (columnas-1, tiras)

for a, n in ((tc, 'tc'), (sw, 'sw')):
    for axis, lab in ((0, 'H'), (1, 'V')):
        m = steps(a, axis, 200)
        np.save(CACHE + f'steps_{n}_{lab}.npy', m)
        # filas/columnas donde muchas tiras tienen un salto
        score = (np.abs(m) >= 6).sum(axis=1)
        top = np.argsort(score)[::-1][:12]
        print(n, lab, 'tiras:', m.shape[1], 'top (pos, nº tiras con |salto|>=6, mediana del salto):')
        for t in sorted(top):
            print('   ', t, '->', t + 1, score[t], float(np.median(m[t])))
