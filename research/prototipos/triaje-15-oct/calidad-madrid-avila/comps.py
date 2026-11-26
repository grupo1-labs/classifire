"""Trozos del fuego activo y del área quemada (all) frente a EMS 26 jul; distancias de las llamas EMS."""
import json, time, csv
import numpy as np, cv2
from common import *

t0 = time.time()
SC = 12.346  # m/px del registro
swir = load(SWIR)
E = ems()
d = masks("all")
# distancia (px) a lo quemado de EMS y al fuego activo
dist_ems = cv2.distanceTransform((~E["ems_ba"]).astype(np.uint8), cv2.DIST_L2, 5)
dist_af = cv2.distanceTransform((~d["af"]).astype(np.uint8), cv2.DIST_L2, 5)
print("dt", f"{time.time()-t0:.1f}s", flush=True)

pl = json.load(open(f"{MD}/ems_aoi03_m2_pl.json"))
pd = []
for x, y in pl["points_px"]:
    xi, yi = int(round(x)), int(round(y))
    pd.append(float(dist_af[yi, xi]) * SC)
pd = np.array(pd)
print("EMS llamas activas (22): distancia al fuego activo nuestro (m): ", np.round(np.sort(pd)).astype(int).tolist())
print(" <=100 m:", int((pd <= 100).sum()), " <=250 m:", int((pd <= 250).sum()), " <=500 m:", int((pd <= 500).sum()))
# frentes EMS: fracción de vértices a <= 250 m de nuestro fuego activo
fv = []
for l in pl["lines_px"]:
    pts = np.array(l)
    # muestrea cada segmento cada ~2 px
    for a, b in zip(pts[:-1], pts[1:]):
        n = max(2, int(np.hypot(*(b - a)) / 2))
        for t in np.linspace(0, 1, n):
            p = a + (b - a) * t
            fv.append(float(dist_af[int(round(p[1])), int(round(p[0]))]) * SC)
fv = np.array(fv)
print("frentes EMS (muestras):", len(fv), " a <=250 m del fuego activo:", round(float((fv <= 250).mean()), 3), " <=500 m:", round(float((fv <= 500).mean()), 3))

rows = []
for name, mk in [("active_fire", d["af"]), ("burned_area", d["ba"])]:
    n, lab, st, cen = cv2.connectedComponentsWithStats(mk.astype(np.uint8), connectivity=8)
    print(name, "trozos:", n - 1, f"{time.time()-t0:.1f}s", flush=True)
    idx = np.arange(1, n)
    if name == "burned_area":
        idx = idx[st[1:, cv2.CC_STAT_AREA] >= 300]  # solo los de >= 300 px (4,6 ha)
    labs = lab.ravel()
    # medias por trozo con bincount
    cnt = np.bincount(labs, minlength=n).astype(float)
    sw = swir.reshape(-1, 3).astype(float)
    mean_rgb = [np.bincount(labs, weights=sw[:, c], minlength=n) / np.maximum(cnt, 1) for c in range(3)]
    mind = np.full(n, np.inf)
    np.minimum.at(mind, labs, dist_ems.ravel())
    in_aoi = np.bincount(labs, weights=E["ems_aoi"].ravel().astype(float), minlength=n) / np.maximum(cnt, 1)
    in_ems = np.bincount(labs, weights=E["ems_ba"].ravel().astype(float), minlength=n) / np.maximum(cnt, 1)
    hi = np.bincount(labs, weights=(d["af_high"] if name == "active_fire" else d["ba_high"]).ravel().astype(float), minlength=n)
    for i in idx:
        x, y, w, h, a = st[i]
        rows.append(dict(layer=name, id=int(i), area_px=int(a), area_ha=round(a * SC * SC / 1e4, 2), high_px=int(hi[i]),
                         cx=int(cen[i][0]), cy=int(cen[i][1]), x0=int(x), y0=int(y), w=int(w), h=int(h),
                         swir_r=int(mean_rgb[0][i]), swir_g=int(mean_rgb[1][i]), swir_b=int(mean_rgb[2][i]),
                         dist_ems_m=round(float(mind[i]) * SC), frac_in_aoi=round(float(in_aoi[i]), 3), frac_in_ems=round(float(in_ems[i]), 3)))
with open(f"{OUT}/componentes_all.csv", "w", newline="") as f:
    wr = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    wr.writeheader(); wr.writerows(rows)

af = [r for r in rows if r["layer"] == "active_fire"]
far = [r for r in af if r["dist_ems_m"] > 1000]
print(f"fuego activo: {len(af)} trozos, {sum(r['area_px'] for r in af)} px; a >1 km de lo quemado EMS: {len(far)} trozos, {sum(r['area_px'] for r in far)} px, con nivel alto: {sum(1 for r in far if r['high_px']>0)}")
far2 = [r for r in af if r["dist_ems_m"] > 3000]
print(f"  a >3 km: {len(far2)} trozos, {sum(r['area_px'] for r in far2)} px, con nivel alto {sum(1 for r in far2 if r['high_px']>0)}")
for r in sorted(far, key=lambda r: -r["area_px"])[:40]:
    print("   AF lejos", r)
ba = [r for r in rows if r["layer"] == "burned_area"]
out = [r for r in ba if r["frac_in_aoi"] < 0.05]
print(f"área quemada >=300 px: {len(ba)} trozos; fuera de la AOI EMS: {len(out)} trozos, {sum(r['area_px'] for r in out)} px = {sum(r['area_ha'] for r in out):.0f} ha")
for r in sorted(out, key=lambda r: -r["area_px"])[:25]:
    print("   BA fuera", r)
print("fin", f"{time.time()-t0:.1f}s")
