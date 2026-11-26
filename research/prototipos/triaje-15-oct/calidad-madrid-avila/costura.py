import numpy as np
from common import *
for name, p in [("TC", TC), ("SWIR", SWIR)]:
    a = load(p).astype(np.float32).mean(axis=2)
    # salto medio entre columnas vecinas (filas 2000-6000) y entre filas vecinas (columnas 0-5500)
    dc = np.abs(np.diff(a[2000:6000], axis=1)).mean(axis=0)
    dr = np.abs(np.diff(a[:, 0:5500], axis=0)).mean(axis=1)
    # señal con signo: media de la diferencia (una costura de brillo da un salto con signo constante)
    sc = np.diff(a[2000:6000], axis=1).mean(axis=0)
    sr = np.diff(a[:, 0:5500], axis=0).mean(axis=1)
    ic = np.argsort(-np.abs(sc))[:5]; ir = np.argsort(-np.abs(sr))[:5]
    print(name, "columnas con mayor salto medio con signo:", [(int(i), round(float(sc[i]), 2)) for i in ic])
    print(name, "filas con mayor salto medio con signo:", [(int(i), round(float(sr[i]), 2)) for i in ir])
    # brillo medio a cada lado de x=5975 (filas 2000-6000) y de y=1525 (cols 0-5500)
