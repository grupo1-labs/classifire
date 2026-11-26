"""Exploración: la cadena con ganchos = la de la aplicación, y cuánto marca junto al agua."""
import sys
import time

import comun
from scipy import ndimage as ndi

fecha, entrada = sys.argv[1], sys.argv[2]
t = time.time()
c = comun.cargar(fecha, entrada)
q, et, b = comun.cadena(c.scene, c.fire, devolver_etapas=True)
print(fecha, entrada, "carga", round(time.time() - t, 1), "s; igual que la app:", bool((q == c.app_burned).all()),
      "quemado", round(q.sum() * c.px_ha), "ha")
real, fp = comun.verdad(c)
wc = comun.worldcover_agua(c)
print(" real", round((q & real).sum() * c.px_ha), "fp", round((q & fp).sum() * c.px_ha),
      "fp en WorldCover agua o ≤60 m", round((q & fp & (ndi.distance_transform_edt(~wc) * c.scale_m <= 60)).sum() * c.px_ha))
