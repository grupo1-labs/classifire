"""Mecanismo (paso 1 de la investigación): perfiles de las bandas al cruzar la orilla, en las bandas L2A originales y en
el PNG, por fecha y por embalse. La orilla de referencia es el agua de Sen2Cor (SCL = 6) de bandas.tif: solo
mide, ninguna regla la usa.

Salida: perfil.json (por fecha y entrada, la mediana por anillo de distancia) y embalses.json (por masa de
agua, lo marcado a ≤ 60 m)."""
import json
import sys

import comun
import numpy as np
import rasterio
from pyproj import Transformer
from scipy import ndimage as ndi

FECHAS = sys.argv[1:] or ["16jul", "24jul", "26jul", "29jul", "2ago", "8ago", "tc13ago"]
ANILLOS = list(range(-3, 7))  # px de 20 m; < 0 dentro del agua


def agua_scl(escena, min_px=100):
    with rasterio.open(comun.REPO / escena / "bandas.tif") as s:
        d = {n: s.read(i + 1) for i, n in enumerate(s.descriptions)}
    a = ndi.binary_fill_holes(ndi.binary_opening(d["SCL"] == 6))
    lab, n = ndi.label(a)
    tam = np.bincount(lab.ravel())
    return np.isin(lab, np.nonzero(tam >= min_px)[0][1:]), lab, d


def anillos(agua):
    din, dout = ndi.distance_transform_edt(agua), ndi.distance_transform_edt(~agua)
    return np.where(agua, -din, dout)


res, emb = {}, {}
for fecha in FECHAS:
    c = comun.cargar(fecha, "png-lineal")
    escena = json.loads((c.folder / "caso.json").read_text())["escena"]
    agua, lab, d = agua_scl(escena)
    signed = anillos(agua)
    q, et, b = comun.cadena(c.scene, c.fire, devolver_etapas=True)
    real, fp, wc = comun.verdad_cache(c)
    orig = {k: d[k].astype(np.float32) / 1e4 for k in ("B03", "B04", "B8A", "B12")}
    png = {k: b[k] for k in ("B03", "B04", "B8A", "B12")}
    filas = []
    for k in ANILLOS:
        m = (signed > k - 1) & (signed <= k) & c.scene.valid
        if not m.any():
            continue
        fila = {"anillo_px": k, "ha": round(float(m.sum() * c.px_ha))}
        for nom, bb in (("bandas", orig), ("png", png)):
            tot = bb["B8A"] + bb["B12"]
            nbr = (bb["B8A"] - bb["B12"]) / np.maximum(tot, 1e-6)
            fila[nom] = {k2: round(float(np.median(v[m])), 3) for k2, v in bb.items()}
            fila[nom]["NBR"] = round(float(np.median(nbr[m])), 3)
            fila[nom]["pasa_nbr_pct"] = round(float(((nbr < -0.1) & (tot >= 0.1))[m].mean() * 100), 1)
        mm = m & q
        if mm.any():
            fila["marcado_bandas"] = {k2: round(float(np.median(v[mm])), 3) for k2, v in orig.items()}
            fila["marcado_png"] = {k2: round(float(np.median(v[mm])), 3) for k2, v in png.items()}
        fila["marcado_pct"] = round(float(q[m].mean() * 100), 2)
        fila["marcado_ha"] = round(float(q[m].sum() * c.px_ha), 1)
        fila["marcado_por_cierre_ha"] = round(float((q & ~et["filtros"])[m].sum() * c.px_ha), 1)
        fila["marcado_fp_ha"] = round(float((q & fp)[m].sum() * c.px_ha), 1)
        filas.append(fila)
    res[fecha] = filas
    # por masa de agua: lo marcado a ≤ 3 px (dentro o fuera), y la distancia al fuego activo
    to = Transformer.from_crs(c.crs, "EPSG:4326", always_xy=True)
    dfuego = ndi.distance_transform_edt(~c.fire) * c.scale_m / 1000 if c.fire.any() else np.full(c.shape, np.inf)
    zona = np.abs(signed) <= 3
    near_lab = ndi.distance_transform_edt(lab == 0, return_distances=False, return_indices=True)
    lab_cerca = lab[near_lab[0], near_lab[1]]
    filas = []
    for i, sl in enumerate(ndi.find_objects(lab), 1):
        if sl is None:
            continue
        tam = int((lab[sl] == i).sum())
        if tam < 100:
            continue
        m = zona & (lab_cerca == i)
        marc = q & m
        cy, cx = ndi.center_of_mass(lab == i)
        lon, lat = to.transform(*(c.T * (cx, cy)))
        filas.append({"lat": round(lat, 4), "lon": round(lon, 4), "agua_ha": round(tam * c.px_ha),
                      "orilla_ha": round(float(m.sum() * c.px_ha)), "marcado_ha": round(float(marc.sum() * c.px_ha), 1),
                      "marcado_fp_ha": round(float((marc & fp).sum() * c.px_ha), 1),
                      "marcado_real_ha": round(float((marc & real).sum() * c.px_ha), 1),
                      "km_al_fuego": round(float(np.median(dfuego[marc])), 1) if marc.any() else None})
    emb[fecha] = sorted(filas, key=lambda f: -f["marcado_ha"])
    print(fecha, json.dumps(res[fecha][:1]), "...")
    for f in emb[fecha][:6]:
        print("  ", f)
    for f in res[fecha]:
        print(f"  {f['anillo_px']:3d} {f['ha']:7.0f} ha  bandas B8A {f['bandas']['B8A']:.3f} B12 {f['bandas']['B12']:.3f} NBR {f['bandas']['NBR']:+.2f} pasa {f['bandas']['pasa_nbr_pct']:5.1f}% | png B8A {f['png']['B8A']:.3f} B12 {f['png']['B12']:.3f} pasa {f['png']['pasa_nbr_pct']:5.1f}% | marcado {f['marcado_ha']:6.1f} ha {f.get('marcado_bandas')} (cierre {f['marcado_por_cierre_ha']:5.1f}, fp {f['marcado_fp_ha']:5.1f})")

out = comun.AQUI / "perfil.json"
old = json.loads(out.read_text()) if out.exists() else {}
old.update({"perfil": {**old.get("perfil", {}), **res}, "embalses": {**old.get("embalses", {}), **emb}})
out.write_text(json.dumps(old, ensure_ascii=False, indent=1))
