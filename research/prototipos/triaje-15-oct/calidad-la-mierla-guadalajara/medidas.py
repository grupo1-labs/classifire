# Cifras: recall del fuego frente a Wildfires en la zona del incendio, perímetro exterior frente al total,
# qué añadiría un umbral de NBR más suave, y el agua.
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from wildfire.core.measures.vectorize import perimeter
O = Path("/tmp/triaje-15-oct/calidad-la-mierla-guadalajara")
D = Path("data/reto/la-mierla-guadalajara")
P = "2026-07-21-00_00_2026-07-21-23_59_Sentinel-2_L2A_"
M = np.load(O / "masks.npz"); V = np.load(O / "envolvente.npz"); wfire = np.load(O / "wf_fire.npy")
sw = np.asarray(Image.open(D / f"{P}SWIR.jpg").convert("RGB")).astype(int)
E8 = np.ones((3, 3), bool)
burned, fire, smoke, nbr, b8a, b12 = M["burned"], M["fire"], M["smoke"], M["nbr"], M["b8a"], M["b12"]
env = V["env"]
# 1) Fuego: solo focos Wildfires dentro de la zona del incendio (envolvente ∪ humo, dilatada 20 px)
zone = ndi.binary_dilation(env | smoke, iterations=20)
wz = wfire & zone
lab, n = ndi.label(wz, E8); sz = np.array(ndi.sum(wz, lab, range(1, n + 1)))
near = ndi.binary_dilation(fire, E8, iterations=2)
hit = np.array(ndi.maximum(near, lab, range(1, n + 1)), bool)
for t in (1, 3, 10):
    k = sz >= t
    print(f"focos WF en la zona >= {t} px: {k.sum()}, cogidos {hit[k].sum()} ({hit[k].mean():.0%}); px {sz[k & hit].sum():.0f}/{sz[k].sum():.0f}")
com = ndi.center_of_mass(wz, lab, range(1, n + 1))
print("perdidos en la zona (px,x,y):", sorted([(int(sz[i]), int(com[i][1]), int(com[i][0])) for i in range(n) if not hit[i] and sz[i] >= 3], reverse=True))
# 2) Perímetro
lab_b, nb = ndi.label(burned, E8); s = np.bincount(lab_b.ravel()); s[0] = 0
main = lab_b == s.argmax()
print("perímetro total (JSON) px:", round(perimeter(burned)), "| trozo mayor:", round(perimeter(main)),
      "| trozo mayor sin huecos:", round(perimeter(ndi.binary_fill_holes(main))), "| envolvente (cierre 8 px + relleno):", round(perimeter(env)))
print("trozos:", nb, "| trozos >= 100 px:", int((s >= 100).sum()), "| px en trozos < 100 px:", int(s[(s > 0) & (s < 100)].sum()))
# 3) ¿Qué añade un NBR más suave? dentro de la envolvente frente a fuera (fuera = falso positivo probable)
domain = (b8a + b12) >= 0.1
for th in (-0.05, 0.0):
    add = domain & (nbr < th) & ~burned & ~(nbr < -0.1)
    print(f"NBR < {th}: añade {add.sum()} px; dentro de la envolvente {(add & env).sum()}, en el humo {(add & smoke).sum()}, fuera de ambos {(add & ~env & ~smoke).sum()}")
# 4) Agua: píxeles muy oscuros en la SWIR (embalses) y lo marcado en ellos o en su orilla
water = (sw.sum(-1) < 60)
water = ndi.binary_opening(water, iterations=1)
lw, nw = ndi.label(water, E8); sw_ = np.bincount(lw.ravel()); sw_[0] = 0
big_w = np.isin(lw, np.flatnonzero(sw_ >= 300))
print("agua (SWIR suma < 60, trozos >= 300 px):", big_w.sum(), "px en", int((sw_ >= 300).sum()), "masas")
print("  quemado sobre el agua:", (burned & big_w).sum(), "| quemado a <= 2 px de la orilla:", (burned & ndi.binary_dilation(big_w, iterations=2) & ~big_w).sum(),
      "| fuego sobre el agua:", (fire & big_w).sum(), "| humo sobre el agua:", (smoke & big_w).sum())
for i in np.flatnonzero(sw_ >= 300):
    m = lw == i; ys, xs = np.nonzero(m)
    ring = ndi.binary_dilation(m, iterations=3) & ~m
    print(f"  masa {i}: {m.sum()} px, caja x {xs.min()}-{xs.max()} y {ys.min()}-{ys.max()}, quemado dentro {(burned & m).sum()}, en la orilla (3 px) {(burned & ring).sum()}/{ring.sum()}")
# 5) Humo sobre la cicatriz: cuánto de la envolvente toca el humo
print("humo px:", smoke.sum(), "| humo ∩ envolvente:", (smoke & env).sum(), "| quemado dentro del humo:", (burned & smoke).sum())
