"""BA-1 y AF-1: por qué se quedan los trozos del este (x > 5500) en el -all reproducido."""
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import KDTree

S = np.load("/tmp/triaje-15-oct/verificar-madrid-avila/estado_none.npz")
SCALE = 12.346044069818078
HA = SCALE**2 / 1e4
EIGHT = np.ones((3, 3), bool)
lab_img, sizes = S["lab_img"], S["sizes"]
on_fire, on_fire_high, anchors = S["on_fire"], S["on_fire_high"], S["anchors"]
near_by_dist, final_keep = S["near_by_dist"], S["final_keep"]
ba_mask, af_mask, af_level = S["ba_mask"], S["af_mask"], S["af_level"]
biggest = int(S["biggest"])
H, W = ba_mask.shape
print("px a ha", HA, "ancla min px", 30e4 / SCALE**2, "radio px", 5000 / SCALE)
print("anclas (>=30 ha con carbon + mayor):", int(anchors.sum()))
# anclas por posicion
ys, xs = np.nonzero(lab_img)
lab = lab_img[ys, xs] - 1
cx = np.bincount(lab, xs, minlength=sizes.size) / np.maximum(sizes, 1)
cy = np.bincount(lab, ys, minlength=sizes.size) / np.maximum(sizes, 1)
for i in np.flatnonzero(anchors):
    print(f"  ancla {i}: {sizes[i]*HA:.0f} ha, centroide ({cx[i]:.0f},{cy[i]:.0f}), fuego encima={on_fire[i]}, alto={on_fire_high[i]}")

# trozos finales (con cierre), 8-vecindad
L, n = ndi.label(ba_mask, EIGHT)
idx = np.arange(1, n + 1)
area = ndi.sum(ba_mask, L, idx)
com = np.array(ndi.center_of_mass(ba_mask, L, idx))
east = com[:, 1] > 5500
print(f"\nfinal: {n} trozos, {area.sum()*HA:.0f} ha; este (centroide x>5500): {east.sum()} trozos, {area[east].sum()*HA:.0f} ha")
# con fuego activo encima (cualquier nivel)
af_on = np.zeros(n + 1, bool)
af_on[L[af_mask & ba_mask]] = True
af_on = af_on[1:]
afh = np.zeros(n + 1, bool)
afh[L[af_mask & (af_level == 3) & ba_mask]] = True if (af_level == 3).any() else False
print("niveles AF presentes:", np.unique(af_level[af_mask], return_counts=True))
print(f"este con AF encima: {(east & af_on).sum()} trozos, {area[east & af_on].sum()*HA:.0f} ha")

# por qué se queda cada pieza previa al cierre en el este
pre_east = (cx > 5500) & final_keep
reason = np.where(on_fire, "fuego", np.where(anchors, "ancla30ha", np.where(near_by_dist, "cerca", "?")))
for r in ["fuego", "ancla30ha", "cerca", "?"]:
    m = pre_east & (reason == r)
    print(f"  pre-cierre este, motivo {r}: {m.sum()} trozos, {sizes[m].sum()*HA:.0f} ha")
m = pre_east & on_fire
print(f"  de los que tienen fuego: con fuego alto {(m & on_fire_high).sum()} trozos ({sizes[m & on_fire_high].sum()*HA:.0f} ha), solo bajo/medio {(m & ~on_fire_high).sum()} ({sizes[m & ~on_fire_high].sum()*HA:.0f} ha)")

# objetos concretos del hallazgo
def at(x0, x1, y0, y1, name):
    sub = L[y0:y1, x0:x1]
    ids, cnt = np.unique(sub[sub > 0], return_counts=True)
    for i, c in sorted(zip(ids, cnt), key=lambda t: -t[1])[:3]:
        k = i - 1
        sl = ndi.find_objects((L == i).astype(np.uint8))[0]
        # piezas previas que contiene
        pre = np.unique(lab_img[L == i])
        pre = pre[pre > 0] - 1
        rs = {r: float(sizes[pre[reason[pre] == r]].sum() * HA) for r in ["fuego", "ancla30ha", "cerca"]}
        afpx = int((af_mask & (L == i)).sum())
        afl = np.unique(af_level[af_mask & (L == i)], return_counts=True)
        print(f"{name}: trozo {i} {area[k]*HA:.0f} ha, centroide ({com[k,1]:.0f},{com[k,0]:.0f}), bbox x {sl[1].start}-{sl[1].stop} y {sl[0].start}-{sl[0].stop}, AF px {afpx} niveles {afl}, ha por motivo {rs}")

at(8385, 8527, 3523, 3670, "madrid_centro")
for (x, y) in [(7675, 4882), (8141, 4946), (7939, 4770), (8279, 4523)]:
    at(x - 3, x + 4, y - 3, y + 4, f"fuenla/parla ({x},{y})")
for (x, y) in [(9374, 3007), (9335, 2745), (9218, 2886)]:
    at(x - 3, x + 4, y - 3, y + 4, f"aeropuerto ({x},{y})")

# ¿cuánto del este se iría si el ancla fuese solo el fuego alto + mayor y los 30 ha encadenados a ≤5 km?
