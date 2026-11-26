"""¿Por qué siguen los trozos de orilla lejos del fuego? Por cada trozo final que toca la franja del agua
(WorldCover ≤ 60 m), qué lo deja pasar la cercanía: el fuego activo, ser ancla (≥ 30 ha con carbón) o estar
a ≤ 5 km de un ancla, y cuál."""
import json
import sys

import comun
import numpy as np
from pyproj import Transformer
from scipy import ndimage as ndi

from wildfire.core.detectors import burned_area as ba

fecha, entrada = (sys.argv[1:] + ["16jul", "png-lineal"])[:2]
c = comun.cargar(fecha, entrada)
q, et, b = comun.cadena(c.scene, c.fire, devolver_etapas=True)
wc = comun.worldcover_agua(c)
orilla = ndi.distance_transform_edt(~wc) * c.scale_m <= 60
burned = et["pixel"]
comps = ba._components(burned, c.fire, b["B04"], b["B8A"])
sizes, label = comps.sizes, comps.label
biggest = int(np.argmax(sizes))
anchors = ba._with_char(comps, label == biggest) & (sizes >= ba.ANCHOR_MIN_HA * 1e4 / c.scale_m**2)
anchors[biggest] = True
sin_carbon = ba._without_char(comps)
to = Transformer.from_crs(c.crs, "EPSG:4326", always_xy=True)
W = c.scene.width


def centro(i):
    p = comps.pixels[label == i]
    r, col = np.divmod(p, W)
    lon, lat = to.transform(*(c.T * (col.mean(), r.mean())))
    return round(lat, 4), round(lon, 4), r, col


anc = {}
for i in np.nonzero(anchors)[0]:
    lat, lon, r, col = centro(i)
    anc[int(i)] = dict(lat=lat, lon=lon, ha=round(sizes[i] * c.px_ha, 1), mayor=bool(i == biggest),
                       orilla_pct=round(float(orilla[r, col].mean() * 100), 1), fuego=bool(comps.on_fire[i]))
print("anclas:", json.dumps(anc, ensure_ascii=False))
fire_rc = np.argwhere(c.fire)
filas = []
for i in range(sizes.size):
    lat, lon, r, col = centro(i)
    o = orilla[r, col]
    if not o.any() or sin_carbon[i] or not q[r, col].any():
        continue
    if comps.on_fire[i]:
        por = "fuego activo encima"
    elif anchors[i]:
        por = "es ancla"
    else:
        d = {k: np.min(np.hypot(*(np.array(np.divmod(comps.pixels[label == k], W)).T[:, None, :] -
                                  np.column_stack((r, col))[None]).T[:2]))
             for k in anc} if False else {}
        dmin, quien = np.inf, None
        pts = np.column_stack((r, col))
        for k in anc:
            pk = np.column_stack(np.divmod(comps.pixels[label == k], W))[::7]
            dd = np.min(np.hypot(pts[:, None, 0] - pk[None, :, 0], pts[:, None, 1] - pk[None, :, 1])) * c.scale_m
            if dd < dmin:
                dmin, quien = dd, k
        if len(fire_rc):
            df = np.min(np.hypot(pts[:, None, 0] - fire_rc[None, :, 0], pts[:, None, 1] - fire_rc[None, :, 1])) * c.scale_m
            if df < dmin:
                dmin, quien = df, "fuego"
        por = f"a {dmin / 1000:.1f} km de {'el fuego' if quien == 'fuego' else 'el ancla ' + str(quien)}"
    filas.append(dict(lat=lat, lon=lon, ha=round(sizes[i] * c.px_ha, 2), orilla_pct=round(float(o.mean() * 100)), por=por))
filas.sort(key=lambda f: -f["ha"])
tot = sum(f["ha"] for f in filas)
print(f"{len(filas)} trozos que tocan la orilla, {tot:.1f} ha (antes del cierre)")
from collections import Counter

print("por ancla (ha):", {k: round(v, 1) for k, v in sum((Counter({f["por"].split(" de ")[-1]: f["ha"]}) for f in filas), Counter()).items()})
for f in filas[:25]:
    print(" ", f)
