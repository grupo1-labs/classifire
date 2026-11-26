"""Estimación grosera de lo quemado bajo el humo que no se marca: en la SWIR renderizada, R (B12) > G (B8A) + 5,
dentro del humo, a <= 5 km del fuego activo, fuera del área quemada (all). No es reflectancia: es un orden de magnitud."""
import numpy as np, cv2
from common import *
SC = 12.346
sw = load(SWIR).astype(np.int16)
d = masks("all"); E = ems()
dist = cv2.distanceTransform((~d["af"]).astype(np.uint8), cv2.DIST_L2, 5)
near = dist * SC <= 5000
cand = (sw[..., 0] > sw[..., 1] + 5)
for nm, zone in [("bajo humo", d["smoke"] & near), ("sin humo", ~d["smoke"] & near)]:
    z = zone.sum(); c = (cand & zone); miss = c & ~d["ba"]
    print(f"{nm}: zona {z*SC*SC/1e4:.0f} ha; R>G+5: {c.sum()*SC*SC/1e4:.0f} ha; de eso sin marcar: {miss.sum()*SC*SC/1e4:.0f} ha ({miss.sum()/max(c.sum(),1):.0%}); fuera de la AOI EMS: {(miss & ~E['ems_aoi']).sum()*SC*SC/1e4:.0f} ha")
